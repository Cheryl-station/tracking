#!/usr/bin/env python3
"""Generate HTML/CSV reports for tracking event validation."""

from __future__ import annotations

import argparse
import csv
import html
from pathlib import Path

from common import load_json


FIELDS = [
    "event_name",
    "trigger",
    "occurrence",
    "stage",
    "status",
    "field",
    "expected",
    "actual",
    "db_value",
    "reason",
]


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate tracking event validation report")
    parser.add_argument("--result", required=True, help="Validation result JSON")
    parser.add_argument("--html", help="Output HTML report")
    parser.add_argument("--csv", help="Output CSV report")
    args = parser.parse_args()

    result = load_json(args.result)
    if args.html:
        write_html(args.html, result)
        print(f"HTML report written: {args.html}")
    if args.csv:
        write_csv(args.csv, result)
        print(f"CSV report written: {args.csv}")
    if not args.html and not args.csv:
        parser.error("At least one of --html or --csv is required")
    return 0


def write_csv(path: str, result: dict) -> None:
    with open(path, "w", encoding="utf-8-sig", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        for check in result.get("checks", []):
            writer.writerow({field: _stringify(check.get(field)) for field in FIELDS})


def write_html(path: str, result: dict) -> None:
    summary = result.get("summary", {})
    rows = []
    for check in result.get("checks", []):
        status = check.get("status", "")
        cells = "".join(f"<td>{html.escape(_stringify(check.get(field)))}</td>" for field in FIELDS)
        rows.append(f'<tr class="{html.escape(status)}">{cells}</tr>')
    content = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Tracking Event Validation Report</title>
  <style>
    body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; margin: 24px; }}
    table {{ border-collapse: collapse; width: 100%; font-size: 13px; }}
    th, td {{ border: 1px solid #ddd; padding: 8px; vertical-align: top; }}
    th {{ background: #f5f5f5; text-align: left; }}
    tr.failed {{ background: #fff1f0; }}
    tr.warning {{ background: #fffbe6; }}
    tr.passed {{ background: #f6ffed; }}
    .summary {{ display: flex; gap: 16px; margin: 16px 0; }}
    .summary div {{ padding: 10px 12px; border-radius: 6px; background: #f5f5f5; }}
  </style>
</head>
<body>
  <h1>Tracking Event Validation Report</h1>
  <div class="summary">
    <div>Total: {summary.get("total_checks", 0)}</div>
    <div>Passed: {summary.get("passed", 0)}</div>
    <div>Failed: {summary.get("failed", 0)}</div>
    <div>Warnings: {summary.get("warnings", 0)}</div>
  </div>
  <table>
    <thead><tr>{''.join(f'<th>{html.escape(field)}</th>' for field in FIELDS)}</tr></thead>
    <tbody>
      {''.join(rows)}
    </tbody>
  </table>
</body>
</html>
"""
    Path(path).write_text(content, encoding="utf-8")


def _stringify(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        import json
        return json.dumps(value, ensure_ascii=False)
    return str(value)


if __name__ == "__main__":
    raise SystemExit(main())
