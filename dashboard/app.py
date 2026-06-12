import sqlite3
import os
from flask import Flask, render_template, session, redirect, url_for, request, jsonify

app = Flask(__name__)
app.secret_key = 'my_super_secret_key_888'

# 数据库文件路径
DB_FILE = 'passwords.db'
ADMIN_USER = 'admin'
ADMIN_PASS = 'security2025'

def get_db_stats():
    """
    针对 7 列新表结构优化的数据获取函数
    对标申报书任务 2.3：攻击数据收集与分析平台 [cite: 327, 568]
    """
    try:
        # 使用只读模式打开，防止与 Consumer 发生写入冲突
        conn = sqlite3.connect(DB_FILE)
        cursor = conn.cursor()

        # 1. 基础统计：总数、成功、失败
        cursor.execute("SELECT COUNT(*) FROM attack_logs")
        total = cursor.fetchone()[0]
        cursor.execute("SELECT COUNT(*) FROM attack_logs WHERE result='success'")
        success = cursor.fetchone()[0]
        fail = total - success

        # 2. 风险等级统计：用于渲染饼图和柱状图 
        risk_stats = {'HIGH': 0, 'MEDIUM': 0, 'LOW': 0, 'INFO': 0}
        cursor.execute("SELECT risk_level, COUNT(*) FROM attack_logs GROUP BY risk_level")
        rows = cursor.fetchall()
        for r in rows:
            if r[0] in risk_stats:
                risk_stats[r[0]] = r[1]

        # 3. 核心量化指标：计算平均风险分值 [对标申报书 3.1 节量化指标] [cite: 78, 558]
        cursor.execute("SELECT AVG(risk_score) FROM attack_logs WHERE risk_score > 0")
        avg_score = cursor.fetchone()[0]
        avg_score = round(avg_score, 2) if avg_score else 0.0

        # 4. 最新日志：显式指定 7 个字段，确保前端渲染索引正确 [cite: 541, 564]
        # 字段顺序：timestamp, attack_type, payload, http_status, result, risk_level, risk_score
        cursor.execute("SELECT timestamp, attack_type, payload, http_status, result, risk_level, risk_score FROM attack_logs ORDER BY timestamp DESC LIMIT 10")
        logs = cursor.fetchall()

        conn.close()
        return total, success, fail, logs, risk_stats, avg_score
    except Exception as e:
        print(f"⚠️ 数据库读取异常: {e}")
        return 0, 0, 0, [], {'HIGH': 0, 'MEDIUM': 0, 'LOW': 0, 'INFO': 0}, 0.0

@app.route('/login', methods=['GET', 'POST'])
def login():
    error = None
    if request.method == 'POST':
        if request.form['username'] == ADMIN_USER and request.form['password'] == ADMIN_PASS:
            session['logged_in'] = True
            return redirect(url_for('index'))
        else:
            error = '⚠️ 认证失败：账号或口令错误'
    return render_template('login.html', error=error)

@app.route('/logout')
def logout():
    session.pop('logged_in', None)
    return redirect(url_for('login'))

@app.route('/')
def index():
    if not session.get('logged_in'):
        return redirect(url_for('login'))
    
    # 获取最新的统计数据
    total, success, fail, logs, risk_stats, avg_score = get_db_stats()
    
    # 将数据传递给前端模板
    # 其中 risks 变量将直接驱动 Chart.js 重新渲染图表 
    return render_template('index.html', 
                           total=total, 
                           success=success, 
                           fail=fail, 
                           logs=logs, 
                           risks=risk_stats,
                           avg_score=avg_score)

# 提供一个专门给 AJAX 调用的 API 接口，方便图表实时热更新
@app.route('/api/data')
def api_data():
    if not session.get('logged_in'):
        return jsonify({"error": "unauthorized"}), 401
    total, success, fail, logs, risk_stats, avg_score = get_db_stats()
    return jsonify({
        "total": total,
        "success": success,
        "risks": risk_stats,
        "avg_score": avg_score
    })

if __name__ == '__main__':
    # 容器内运行需监听 0.0.0.0
    app.run(host='0.0.0.0', port=5000, debug=False)
