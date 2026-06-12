import sqlite3
import os
from flask import Flask, request, jsonify
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding

app = Flask(__name__)
ENABLE_WAF = os.environ.get("ENABLE_WAF", "0") == "1"
SQL_WAF_KEYWORDS = ("'", "--", " or ", " union ", " select ")

# --- 1. 模拟数据库 (保留原有成果) ---
def init_vuln_db():
    conn = sqlite3.connect(':memory:', check_same_thread=False)
    c = conn.cursor()
    c.execute("CREATE TABLE users (username TEXT, secret_data TEXT)")
    c.execute("INSERT INTO users VALUES ('admin', '这是管理员的机密数据！')")
    c.execute("INSERT INTO users VALUES ('guest', '这是普通数据')")
    conn.commit()
    return conn

db_conn = init_vuln_db()

# --- [新增] 模拟商用密码配置 (符合申报书 1.1 任务) ---
SECRET_KEY = b"zhejiang_univ_16" # 16字节密钥
IV = b"init_vector_1234"      # 16字节初始向量

@app.route('/')
def home():
    return jsonify({
        "status": "running",
        "routes": ["/login", "/search", "/feedback", "/crypto_check"],
        "waf_enabled": ENABLE_WAF
    })

def is_sql_blocked_by_waf(query):
    normalized = f" {query.lower()} "
    return any(keyword in normalized for keyword in SQL_WAF_KEYWORDS)

# --- 原有接口：弱口令 ---
@app.route('/login', methods=['POST'])
def login():
    data = request.get_json()
    if data.get("username") == "admin" and data.get("password") == "admin123":
        return jsonify({"status": "success", "msg": "登录成功！"}), 200
    return jsonify({"status": "fail", "msg": "密码错误"}), 401

# --- 原有接口：SQL 注入 ---
@app.route('/search', methods=['GET'])
def search():
    query = request.args.get('q', '')
    if ENABLE_WAF and is_sql_blocked_by_waf(query):
        return jsonify({"status": "blocked", "msg": "WAF blocked SQL injection payload"}), 403
    sql = f"SELECT * FROM users WHERE username = '{query}'"
    try:
        cursor = db_conn.cursor()
        cursor.execute(sql)
        results = cursor.fetchall()
        return jsonify({"status": "success", "data": results}) if results else (jsonify({"status": "fail"}), 404)
    except Exception as e:
        return jsonify({"status": "error", "msg": str(e)}), 500

# --- 原有接口：XSS 漏洞 ---
@app.route('/feedback', methods=['POST'])
def feedback():
    content = request.get_json().get('content', '')
    return f"提交成功！你的留言是: {content}", 200

# --- [新增] Padding Oracle 密码学漏洞接口 ---
@app.route('/crypto_check', methods=['POST'])
def crypto_check():
    data = request.get_json()
    try:
        encrypted_token = bytes.fromhex(data.get('token', ''))
        # 使用 AES-CBC 模式
        cipher = Cipher(algorithms.AES(SECRET_KEY), modes.CBC(IV))
        decryptor = cipher.decryptor()
        padded_data = decryptor.update(encrypted_token) + decryptor.finalize()
        
        # PKCS7 去填充：如果填充格式错误会抛出 ValueError
        unpadder = padding.PKCS7(128).unpadder()
        unpadder.update(padded_data)
        unpadder.finalize()
        return jsonify({"status": "success", "msg": "Token有效"}), 200
    except ValueError:
        # 【漏洞点】：显式返回 Padding Error，泄露解密状态
        return jsonify({"status": "fail", "msg": "Padding Error"}), 500
    except Exception:
        return jsonify({"status": "error", "msg": "解密失败"}), 403

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000)
