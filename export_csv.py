import sqlite3
import pandas as pd
import os

def export_to_csv():
    db_path = 'passwords.db'
    output_file = 'outputs/attack_data_full.csv'
    
    if not os.path.exists(db_path):
        print("❌ 错误：未找到数据库文件。")
        return

    try:
        conn = sqlite3.connect(db_path)
        # 提取所有核心指标：时间戳、类型、结果、量化风险分、定级
        query = """
        SELECT 
            datetime(timestamp, 'unixepoch', 'localtime') as '时间',
            attack_type as '攻击类型',
            result as '探测结果',
            risk_score as '风险分值',
            risk_level as '风险定级'
        FROM attack_logs
        ORDER BY timestamp ASC
        """
        df = pd.read_sql_query(query, conn)
        conn.close()

        # 导出为带 BOM 的 CSV，确保 Excel 打开不乱码
        os.makedirs('outputs', exist_ok=True)
        df.to_csv(output_file, index=False, encoding='utf-8-sig')
        print(f"✅ CSV 数据已导出至: {output_file}")
        print(f"📊 累计导出记录：{len(df)} 条")

    except Exception as e:
        print(f"❌ 导出失败: {e}")

if __name__ == "__main__":
    export_to_csv()
