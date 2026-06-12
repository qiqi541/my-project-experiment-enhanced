import argparse
import csv
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path


DEFAULT_DB = "passwords.db"


def pct(part, total):
    return round(part / total * 100, 2) if total else 0.0


def fetch_rows(db_path):
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        return conn.execute(
            """
            SELECT timestamp, attack_type, payload, http_status, result, risk_level, risk_score
            FROM attack_logs
            ORDER BY timestamp ASC
            """
        ).fetchall()


def markdown_table(headers, rows):
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(headers)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(cell) for cell in row) + " |")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="Analyze attack_logs and generate paper-ready tables.")
    parser.add_argument("--db", default=DEFAULT_DB, help="SQLite database path.")
    parser.add_argument("--output-dir", default="outputs/experiment_summary", help="Output directory.")
    args = parser.parse_args()

    db_path = Path(args.db)
    if not db_path.exists():
        raise SystemExit(f"Database not found: {db_path}")

    rows = fetch_rows(db_path)
    total = len(rows)
    by_attack = defaultdict(list)
    risk_counts = Counter()
    result_counts = Counter()
    status_counts = Counter()

    for row in rows:
        by_attack[row["attack_type"]].append(row)
        risk_counts[row["risk_level"]] += 1
        result_counts[row["result"]] += 1
        status_counts[str(row["http_status"])] += 1

    attack_rows = []
    for attack_type, items in sorted(by_attack.items()):
        count = len(items)
        success = sum(1 for item in items if item["result"] == "success")
        fail = count - success
        avg_score = round(sum(float(item["risk_score"] or 0) for item in items) / count, 2)
        common_status = Counter(str(item["http_status"]) for item in items).most_common(1)[0][0]
        common_level = Counter(item["risk_level"] for item in items).most_common(1)[0][0]
        sample_payload = items[0]["payload"]
        attack_rows.append([
            attack_type,
            count,
            success,
            fail,
            f"{pct(success, count)}%",
            common_status,
            avg_score,
            common_level,
            sample_payload[:40],
        ])

    risk_rows = []
    for level in ["HIGH", "MEDIUM", "LOW", "INFO"]:
        risk_rows.append([level, risk_counts[level], f"{pct(risk_counts[level], total)}%"])

    summary = {
        "total": total,
        "result_counts": dict(result_counts),
        "risk_counts": dict(risk_counts),
        "http_status_counts": dict(status_counts),
        "attack_type_count": {k: len(v) for k, v in sorted(by_attack.items())},
        "average_risk_score": round(
            sum(float(row["risk_score"] or 0) for row in rows) / total, 2
        ) if total else 0,
    }

    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    (output_dir / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")

    with (output_dir / "attack_logs_export.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["timestamp", "attack_type", "payload", "http_status", "result", "risk_level", "risk_score"])
        for row in rows:
            writer.writerow([row[key] for key in row.keys()])

    md = []
    md.append("# Experiment Summary\n")
    md.append(f"- Total records: {total}")
    md.append(f"- Average risk score: {summary['average_risk_score']}")
    md.append(f"- Result counts: {summary['result_counts']}")
    md.append(f"- HTTP status counts: {summary['http_status_counts']}\n")
    md.append("## Table 1. Vulnerability Reproduction Results\n")
    md.append(markdown_table(
        ["Attack Type", "Count", "Success", "Fail", "Success Rate", "Main HTTP", "Avg DRS", "Risk Level", "Payload Sample"],
        attack_rows,
    ))
    md.append("\n## Table 2. Risk Level Distribution\n")
    md.append(markdown_table(["Risk Level", "Count", "Percent"], risk_rows))
    (output_dir / "paper_tables.md").write_text("\n".join(md), encoding="utf-8")

    print(f"Wrote: {output_dir / 'summary.json'}")
    print(f"Wrote: {output_dir / 'attack_logs_export.csv'}")
    print(f"Wrote: {output_dir / 'paper_tables.md'}")


if __name__ == "__main__":
    main()
