# 小论文实验补强操作指南

本文档用于把项目实验补强为论文可用证据。目标是让论文中的“动态风险评估”“WAF 对比”“高并发鲁棒性”都有可复现的数据来源。

## 1. 准备工作

在项目根目录执行：

```powershell
docker compose down
Remove-Item .\passwords.db -ErrorAction SilentlyContinue
docker compose up --build -d
```

等待 30-60 秒后，访问：

```text
http://localhost:5001
```

登录账号：

```text
admin / security2025
```

需要截图：

- Docker 容器运行状态
- Dashboard 登录页
- Dashboard 有数据后的页面
- producer 日志
- consumer 日志

建议命令：

```powershell
docker compose ps
docker compose logs --tail=80 producer
docker compose logs --tail=80 consumer
```

## 2. 基准漏洞复现实验

目标：生成 SQL 注入、弱口令、XSS、Padding Oracle 四类样本。

让系统运行 30-60 分钟。如果你要保留论文中的“365 轮、1825 组样本”，就要让数据库记录数接近或超过 1825。

查看记录数：

```powershell
docker compose exec consumer python -c "import sqlite3; conn=sqlite3.connect('/app/passwords.db'); print(conn.execute('select count(*) from attack_logs').fetchone()[0])"
```

停止系统后，在宿主机运行统计脚本：

```powershell
python analyze_experiment.py --db passwords.db
```

输出文件：

```text
outputs/experiment_summary/summary.json
outputs/experiment_summary/attack_logs_export.csv
outputs/experiment_summary/paper_tables.md
```

论文中使用：

- `attack_logs_export.csv` 作为原始实验数据附件或截图依据
- `paper_tables.md` 中的表格放入第 5 章实验结果
- `summary.json` 中的总数、平均风险分数、风险等级分布写入实验分析

## 3. WAF 动态判定因子消融实验

目标：证明动态因子 delta 能区分“真实攻击成功”和“被防御拦截的无效攻击”。

### 3.1 无 WAF 场景

```powershell
docker compose down
Remove-Item .\passwords.db -ErrorAction SilentlyContinue
$env:ENABLE_WAF="0"
docker compose up --build -d
```

等待 1-2 分钟，确认 SQL 注入样本会得到 HIGH 风险。

导出统计：

```powershell
python analyze_experiment.py --db passwords.db --output-dir outputs/waf_off
```

截图：

- Dashboard 中 HIGH 数量
- producer 日志中 `sql_injection`
- `outputs/waf_off/paper_tables.md`

### 3.2 开启 WAF 场景

```powershell
docker compose down
Remove-Item .\passwords.db -ErrorAction SilentlyContinue
$env:ENABLE_WAF="1"
docker compose up --build -d
```

等待 1-2 分钟，SQL 注入请求应返回 HTTP 403，producer 会将其记为 fail，风险等级为 INFO，风险分数为 0.0。

导出统计：

```powershell
python analyze_experiment.py --db passwords.db --output-dir outputs/waf_on
```

截图：

- Dashboard 中 INFO 或失败记录变化
- producer 日志中 `sql_injection` 对应风险分为 0.0
- `outputs/waf_on/paper_tables.md`

论文建议写法：

> 为验证动态判定因子 delta 对防御状态的感知能力，本文构造了 WAF 开关对照实验。在关闭 WAF 时，SQL 注入 payload 可穿透 `/search` 端点并返回 HTTP 200，模型将 delta 置为 1，DRS 输出 8.9，风险等级为 HIGH。在开启 WAF 后，模拟防御模块对包含单引号、OR、UNION 等关键字的请求返回 HTTP 403，模型根据响应状态将 delta 置为 0，最终 DRS 降为 0.0。实验结果表明，在本文构造的防御拦截场景下，动态因子能够有效过滤已被拦截的无效攻击尝试。

注意：如果只使用本项目内置的模拟 WAF，论文中应写“模拟 WAF”或“模拟防御模块”，不要写成真实工业 WAF 产品。

## 4. 高并发压测实验

目标：生成吞吐量、延迟、HTTP 状态码分布等性能数据。

保持系统运行后，在宿主机执行：

```powershell
python stress_test.py --target http://localhost:5000 --attack sql --requests 1000 --workers 20 --output outputs/stress_sql.json
```

如果要测试 Padding Oracle：

```powershell
python stress_test.py --target http://localhost:5000 --attack padding_oracle --requests 1000 --workers 20 --output outputs/stress_padding.json
```

输出 JSON 中重点看：

- `requests`
- `workers`
- `total_elapsed_sec`
- `throughput_req_per_sec`
- `latency_ms.avg`
- `latency_ms.p95`
- `status_counts`
- `persisted_delta`
- `loss_rate_percent`

论文建议表格：

| 测试场景 | 请求数 | 并发线程 | 总耗时/s | 平均延迟/ms | P95 延迟/ms | 主要状态码 | 数据丢失率 |
|---|---:|---:|---:|---:|---:|---|---:|
| SQL 注入压测 | 1000 | 20 | 填 stress_sql.json | 填 | 填 | 填 | 填 |
| Padding Oracle 压测 | 1000 | 20 | 填 stress_padding.json | 填 | 填 | 填 | 填 |

如果 `persisted_delta` 为空，说明脚本没有在宿主机找到 `passwords.db` 或容器尚未写回。此时可以只使用 HTTP 性能指标，数据库丢失率需要通过 `analyze_experiment.py` 或容器内 SQL 再确认。

## 5. AHP/DRS 章节建议修改

当前代码实现的核心公式是：

```text
DRS = delta * (0.6 * Impact + 0.4 * (10 - AC))
```

论文中建议如实表述为：

> 本文基于 AHP 思想构建风险指标权重，并在系统实现中采用轻量化双因子评分形式。

如果要让 AHP 更像研究生小论文，建议扩展指标：

| 指标 | 含义 | 建议取值方向 |
|---|---|---|
| Impact | 危害影响 | 越高风险越高 |
| Attack Complexity | 攻击复杂度 | 越高越难利用 |
| Privilege Requirement | 权限需求 | 权限越低风险越高 |
| User Interaction | 用户交互需求 | 越少风险越高 |
| Defense State | 防御穿透状态 | 穿透则风险更高 |

然后补：

- 层次结构图
- 判断矩阵
- 权重向量
- 一致性检验 CR
- 最终 DRS 公式

## 6. 论文需要替换或降调的表述

建议把：

```text
彻底消除误报
```

改为：

```text
在本文构造的模拟防御拦截场景下，模型将被拦截攻击的风险分值降为 0.0，从而降低了该类场景下的高危误报。
```

建议把：

```text
极强工程鲁棒性
```

改为：

```text
在 1000 次并发请求实验中表现出较好的事件缓冲与处理稳定性。
```

建议把：

```text
完美达成秒级响应
```

改为：

```text
实验结果表明，该系统在本文测试环境下能够实现秒级响应。
```

## 7. 最终应收集的论文证据清单

- `outputs/experiment_summary/attack_logs_export.csv`
- `outputs/experiment_summary/paper_tables.md`
- `outputs/waf_off/paper_tables.md`
- `outputs/waf_on/paper_tables.md`
- `outputs/stress_sql.json`
- `outputs/stress_padding.json`
- Dashboard 截图
- Docker 容器状态截图
- producer/consumer 日志截图
- 论文中使用的每张表对应的数据来源说明

