import json
import sqlite3
import os
import time
from kafka import KafkaConsumer
from kafka.errors import NoBrokersAvailable

# 环境变量配置
KAFKA_BROKER = os.environ.get('KAFKA_BROKER', 'kafka:9092')
TOPIC = 'evidence_topic'
DB_FILE = 'passwords.db'

def init_db():
    """初始化 SQLite 数据库并创建表结构 [cite: 569, 575]"""
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    # 增加 risk_score 字段，实现细粒度数据记录，符合申报书量化指标要求 [cite: 99, 105]
    c.execute('''CREATE TABLE IF NOT EXISTS attack_logs
                 (timestamp REAL, attack_type TEXT, payload TEXT, 
                  http_status INTEGER, result TEXT, risk_level TEXT, risk_score REAL)''')
    conn.commit()
    return conn

def get_kafka_consumer():
    """
    带有重试机制的 Kafka 消费者实例化函数 [cite: 579]
    解决 Kafka 启动慢导致的 NoBrokersAvailable 异常 [cite: 579]
    """
    print(f"正在尝试连接 Kafka Broker: {KAFKA_BROKER}...")
    while True:
        try:
            consumer = KafkaConsumer(
                TOPIC,
                bootstrap_servers=[KAFKA_BROKER],
                value_deserializer=lambda x: json.loads(x.decode('utf-8')),
                # 自动重置偏移量，确保不漏掉数据
                auto_offset_reset='earliest' 
            )
            print("Successfully connected to Kafka!")
            return consumer
        except NoBrokersAvailable:
            print("Kafka Broker 尚未就绪，5秒后重试...")
            time.sleep(5)
        except Exception as e:
            print(f"连接发生意外错误: {e}，5秒后重试...")
            time.sleep(5)

def run_consumer():
    """核心消费逻辑 [cite: 569, 575]"""
    conn = init_db()
    c = conn.cursor()
    
    # 获取稳定的消费者实例
    consumer = get_kafka_consumer()
    
    print("Consumer 已启动，正在进行实时数据同步与分析...")

    # 持续监听消息队列 [cite: 569, 579]
    for message in consumer:
        d = message.value
        # 实时打印日志，用于验证动态风险量化模型输出 [cite: 558, 564, 580]
        print(f"[收到数据] 类型: {d.get('attack_type')} | 风险分: {d.get('risk_score', 0.0)} | 状态: {d.get('result')}")
        
        try:
            # 执行数据持久化，支撑后期“攻击数据收集与分析平台” [cite: 48, 569]
            c.execute("INSERT INTO attack_logs VALUES (?, ?, ?, ?, ?, ?, ?)",
                      (d.get('timestamp', time.time()), 
                       d.get('attack_type', 'unknown'), 
                       str(d.get('payload', '')), 
                       d.get('http_status', 0), 
                       d.get('result', 'fail'), 
                       d.get('risk_level', 'INFO'), 
                       d.get('risk_score', 0.0)))
            conn.commit()
        except Exception as e:
            print(f"数据库写入失败: {e}")

if __name__ == '__main__':
    # 外层大循环，防止 run_consumer 内部因为网络抖动彻底退出
    while True:
        try:
            run_consumer()
        except Exception as e:
            print(f"Consumer 运行异常: {e}，系统将在 10 秒后整体重启...")
            time.sleep(10)
