import time
import json
import requests
import os
from kafka import KafkaProducer

KAFKA_BROKER = os.environ.get('KAFKA_BROKER', 'kafka:9092')
TOPIC = 'evidence_topic'
TARGET_BASE = 'http://vuln-web:5000'

# --- [学术化改进] 扩展漏洞特征向量 (申报书 1000 种模型目标) ---
VULN_METRICS = {
    "sql_injection": {"impact": 9.5, "ac": 2.0},
    "brute_force": {"impact": 7.0, "ac": 1.0},
    "xss_attack": {"impact": 4.0, "ac": 3.0},
    "padding_oracle": {"impact": 8.5, "ac": 6.0} # 新增密码攻击指标
}

def get_producer():
    while True:
        try:
            return KafkaProducer(bootstrap_servers=[KAFKA_BROKER],
                                 value_serializer=lambda x: json.dumps(x).encode('utf-8'))
        except: time.sleep(5)

# --- [核心算法] 动态风险量化模型 (保留原有公式) ---
def calculate_dynamic_risk(attack_type, success):
    if not success: return "INFO", 0.0
    metrics = VULN_METRICS.get(attack_type, {"impact": 5.0, "ac": 5.0})
    # Score = (Impact * 0.6) + ((10 - AC) * 0.4)
    score = round((metrics["impact"] * 0.6) + ((10 - metrics["ac"]) * 0.4), 1)
    label = "HIGH" if score >= 8.0 else ("MEDIUM" if score >= 6.0 else "LOW")
    return label, score

def send_evidence(producer, attack_type, target, payload, success, status=0):
    risk_label, risk_score = calculate_dynamic_risk(attack_type, success)
    evidence = {
        "timestamp": time.time(),
        "attack_type": attack_type,
        "target": target,
        "payload": str(payload),
        "result": "success" if success else "fail",
        "http_status": status,
        "risk_level": risk_label,
        "risk_score": risk_score 
    }
    producer.send(TOPIC, value=evidence)
    print(f"[*] 发现威胁: {attack_type} | 风险分: {risk_score} | 结果: {evidence['result']}")

# --- 1. 弱口令模块 (保留) ---
def run_brute_force(producer):
    print(">>> 运行: 弱口令探测")
    url = f"{TARGET_BASE}/login"
    for pwd in ["123456", "admin123"]:
        try:
            resp = requests.post(url, json={"username": "admin", "password": pwd}, timeout=1)
            send_evidence(producer, "brute_force", url, pwd, resp.status_code==200, resp.status_code)
            if resp.status_code == 200: break
        except: pass

# --- 2. SQL 注入模块 (保留) ---
def run_sql_injection(producer):
    print(">>> 运行: SQL 注入探测")
    url = f"{TARGET_BASE}/search"
    payload = "' OR '1'='1"
    try:
        resp = requests.get(url, params={"q": payload}, timeout=1)
        send_evidence(producer, "sql_injection", url, payload, resp.status_code==200, resp.status_code)
    except: pass

# --- 3. XSS 模块 (保留) ---
def run_xss_scan(producer):
    print(">>> 运行: XSS 扫描")
    url = f"{TARGET_BASE}/feedback"
    payload = "<script>alert(1)</script>"
    try:
        resp = requests.post(url, json={"content": payload}, timeout=1)
        success = payload in resp.text
        send_evidence(producer, "xss_attack", url, payload, success, resp.status_code)
    except: pass

# --- 4. [新增] Padding Oracle 密码攻击探测 ---
def run_padding_oracle(producer):
    print(">>> 运行: Padding Oracle 密码攻击探测")
    url = f"{TARGET_BASE}/crypto_check"
    # 模拟构造的错误填充密文
    payload = "00112233445566778899aabbccddeeff" 
    try:
        resp = requests.post(url, json={"token": payload}, timeout=2)
        # 如果返回 500 且包含 Padding 关键词，证明漏洞存在
        success = (resp.status_code == 500 and "Padding" in resp.text)
        send_evidence(producer, "padding_oracle", url, payload, success, resp.status_code)
    except: pass

if __name__ == '__main__':
    p = get_producer()
    while True:
        run_brute_force(p)
        time.sleep(1)
        run_sql_injection(p)
        time.sleep(1)
        run_xss_scan(p)
        time.sleep(1)
        run_padding_oracle(p) # 新增调用
        print("=== [周期结束] 等待5秒 ===\n")
        time.sleep(5)
