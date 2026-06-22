#!/usr/bin/env python3
"""Convert a tracking requirement CSV into tracking_spec.json.

Default CSV columns:
event_name, trigger, field_name, type, required, enum, regex, equals,
db_table, db_field, identity

Use --column-map to adapt different document headers, e.g.
--column-map '{"event_name":"事件名","field_name":"字段名","required":"是否必填"}'
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import OrderedDict
from typing import Any, Dict, List

from common import write_json


DEFAULT_COLUMNS = {
    "event_name": "event_name",
    "trigger": "trigger",
    "field_name": "field_name",
    "type": "type",
    "required": "required",
    "enum": "enum",
    "regex": "regex",
    "equals": "equals",
    "db_table": "db_table",
    "db_field": "db_field",
    "identity": "identity",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Convert tracking requirement CSV to tracking_spec.json")
    parser.add_argument("--csv", required=True, help="Input CSV requirement document")
    parser.add_argument("--out", required=True, help="Output tracking spec JSON")
    parser.add_argument("--column-map", default="{}", help="JSON mapping from canonical column to actual CSV header")
    parser.add_argument("--capture-host", action="append", default=[], help="Host substring to capture; can repeat")
    parser.add_argument("--capture-path", action="append", default=[], help="Path substring to capture; can repeat")
    parser.add_argument("--method", action="append", default=["GET", "POST"], help="HTTP method to capture; can repeat")
    parser.add_argument("--event-field", default="event_name", help="Event name field in uploaded payload")
    parser.add_argument("--db-enabled", action="store_true", help="Enable DB landing checks in generated spec")
    args = parser.parse_args()

    column_map = dict(DEFAULT_COLUMNS)
    column_map.update(json.loads(args.column_map or "{}"))
    spec = build_spec(
        args.csv,
        column_map=column_map,
        capture_hosts=args.capture_host,
        capture_paths=args.capture_path,
        methods=args.method,
        event_field=args.event_field,
        db_enabled=args.db_enabled,
    )
    write_json(args.out, spec)
    print(f"tracking spec written: {args.out}")
    return 0


def build_spec(
    csv_path: str,
    column_map: Dict[str, str],
    capture_hosts: List[str],
    capture_paths: List[str],
    methods: List[str],
    event_field: str,
    db_enabled: bool,
) -> Dict[str, Any]:
    events: "OrderedDict[str, Dict[str, Any]]" = OrderedDict()
    with open(csv_path, "r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        for row_index, row in enumerate(reader, start=2):
            event_name = _cell(row, column_map, "event_name")
            field_name = _cell(row, column_map, "field_name")
            if not event_name or not field_name:
                continue

            event = events.setdefault(event_name, {
                "event_name": event_name,
                "trigger": _cell(row, column_map, "trigger"),
                "required_fields": [],
                "field_rules": {},
                "identity_fields": ["event_name"],
                "db": {
                    "enabled": db_enabled,
                    "table": _cell(row, column_map, "db_table"),
                    "field_mapping": {},
                },
            })
            if _cell(row, column_map, "trigger") and not event.get("trigger"):
                event["trigger"] = _cell(row, column_map, "trigger")
            if _cell(row, column_map, "db_table") and not event["db"].get("table"):
                event["db"]["table"] = _cell(row, column_map, "db_table")

            rule = _field_rule(row, column_map)
            event["field_rules"][field_name] = rule
            if rule.get("required") and field_name not in event["required_fields"]:
                event["required_fields"].append(field_name)

            db_field = _cell(row, column_map, "db_field")
            if db_field:
                event["db"]["field_mapping"][field_name] = db_field
            identity = _cell(row, column_map, "identity")
            if _truthy(identity) and field_name not in event["identity_fields"]:
                event["identity_fields"].append(field_name)

    for event in events.values():
        if "event_name" not in event["field_rules"]:
            event["field_rules"]["event_name"] = {"type": "string", "equals": event["event_name"], "required": True}
        if "event_name" not in event["required_fields"]:
            event["required_fields"].insert(0, "event_name")
        event["db"]["field_mapping"].setdefault("event_name", "event_name")

    return {
        "capture": {
            "host_contains": capture_hosts,
            "path_contains": capture_paths,
            "methods": methods,
            "event_field": event_field,
        },
        "events": list(events.values()),
    }


def _field_rule(row: Dict[str, str], column_map: Dict[str, str]) -> Dict[str, Any]:
    rule: Dict[str, Any] = {}
    field_type = _cell(row, column_map, "type")
    if field_type:
        rule["type"] = _normalize_type(field_type)
    required = _cell(row, column_map, "required")
    if required:
        rule["required"] = _truthy(required)
    enum_value = _cell(row, column_map, "enum")
    if enum_value:
        rule["enum"] = [item.strip() for item in enum_value.replace("，", ",").split(",") if item.strip()]
    regex = _cell(row, column_map, "regex")
    if regex:
        rule["regex"] = regex
    equals = _cell(row, column_map, "equals")
    if equals:
        rule["equals"] = _coerce_literal(equals)
    return rule or {"required": False}


def _cell(row: Dict[str, str], column_map: Dict[str, str], key: str) -> str:
    header = column_map.get(key, key)
    return str(row.get(header, "") or "").strip()


def _truthy(value: str) -> bool:
    return str(value or "").strip().lower() in {"1", "true", "yes", "y", "是", "必填", "required", "需要"}


def _normalize_type(value: str) -> str:
    text = str(value or "").strip().lower()
    mapping = {
        "str": "string",
        "字符串": "string",
        "文本": "string",
        "int": "integer",
        "integer": "integer",
        "整数": "integer",
        "float": "number",
        "double": "number",
        "number": "number",
        "数字": "number",
        "数值": "number",
        "bool": "boolean",
        "boolean": "boolean",
        "布尔": "boolean",
        "object": "object",
        "对象": "object",
        "array": "array",
        "list": "array",
        "数组": "array",
    }
    return mapping.get(text, text or "string")


def _coerce_literal(value: str) -> Any:
    text = str(value).strip()
    if text.lower() == "true":
        return True
    if text.lower() == "false":
        return False
    if text.lower() in {"null", "none"}:
        return None
    try:
        if "." in text:
            return float(text)
        return int(text)
    except ValueError:
        return text


if __name__ == "__main__":
    raise SystemExit(main())

