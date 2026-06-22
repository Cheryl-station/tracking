#!/usr/bin/env python3
"""Validate captured tracking events against a tracking spec."""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from typing import Any, Dict, List, Tuple

from common import event_index, get_path, load_json, load_jsonl, write_json
from db_check import find_landing_record


TYPE_CHECKERS = {
    "string": lambda value: isinstance(value, str),
    "number": lambda value: isinstance(value, (int, float)) and not isinstance(value, bool),
    "integer": lambda value: isinstance(value, int) and not isinstance(value, bool),
    "boolean": lambda value: isinstance(value, bool),
    "object": lambda value: isinstance(value, dict),
    "array": lambda value: isinstance(value, list),
}


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate tracking events")
    parser.add_argument("--spec", required=True, help="Tracking spec JSON")
    parser.add_argument("--events", required=True, help="Captured event JSONL")
    parser.add_argument("--out", required=True, help="Validation result JSON")
    parser.add_argument("--db-config", help="Optional DB config JSON")
    parser.add_argument("--db-timeout", type=int, default=0, help="DB polling timeout seconds")
    args = parser.parse_args()

    spec = load_json(args.spec)
    captured_events = load_jsonl(args.events)
    db_config = load_json(args.db_config) if args.db_config else None

    result = validate(spec, captured_events, db_config=db_config, db_timeout=args.db_timeout)
    write_json(args.out, result)

    summary = result["summary"]
    print(
        f"validated={summary['total_checks']} passed={summary['passed']} "
        f"failed={summary['failed']} warnings={summary['warnings']}"
    )
    return 1 if summary["failed"] else 0


def validate(
    spec: Dict[str, Any],
    captured_events: List[Dict[str, Any]],
    db_config: Dict[str, Any] | None = None,
    db_timeout: int = 0,
) -> Dict[str, Any]:
    events_by_name = event_index(spec)
    grouped = _group_captured_events(captured_events, spec)
    checks: List[Dict[str, Any]] = []

    for event_name, event_spec in events_by_name.items():
        matching = grouped.get(event_name, [])
        checks.extend(_validate_event_presence(event_spec, matching))
        for index, captured in enumerate(matching, start=1):
            payload = captured.get("payload") or {}
            checks.extend(_validate_payload_fields(event_spec, payload, occurrence=index))
            if _event_stage_passed(checks, event_name, index):
                checks.extend(_validate_db_landing(event_spec, payload, db_config, db_timeout, occurrence=index))

    checks.extend(_validate_unknown_events(grouped, events_by_name))
    summary = _summary(checks)
    return {
        "summary": summary,
        "checks": checks,
    }


def _group_captured_events(
    captured_events: List[Dict[str, Any]],
    spec: Dict[str, Any],
) -> Dict[str, List[Dict[str, Any]]]:
    event_field = (spec.get("capture") or {}).get("event_field", "event_name")
    grouped: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for captured in captured_events:
        payload = captured.get("payload") or {}
        event_name = captured.get("event_name") or payload.get(event_field)
        if event_name:
            grouped[str(event_name)].append(captured)
    return grouped


def _validate_event_presence(event_spec: Dict[str, Any], matching: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    event_name = event_spec.get("event_name")
    if not matching:
        return [_check(
            event_name,
            "spec_vs_client",
            "failed",
            "event",
            "event should be uploaded",
            None,
            None,
            "Client did not upload required event",
            event_spec.get("trigger", ""),
        )]
    checks = [_check(
        event_name,
        "spec_vs_client",
        "passed",
        "event",
        "event should be uploaded",
        f"{len(matching)} upload(s)",
        None,
        "Client uploaded event",
        event_spec.get("trigger", ""),
    )]
    max_count = event_spec.get("max_count")
    if max_count is not None and len(matching) > int(max_count):
        checks.append(_check(
            event_name,
            "spec_vs_client",
            "failed",
            "event",
            f"max_count <= {max_count}",
            len(matching),
            None,
            "Client uploaded event too many times",
            event_spec.get("trigger", ""),
        ))
    return checks


def _validate_payload_fields(event_spec: Dict[str, Any], payload: Dict[str, Any], occurrence: int = 1) -> List[Dict[str, Any]]:
    event_name = event_spec.get("event_name")
    checks: List[Dict[str, Any]] = []
    required_fields = set(event_spec.get("required_fields") or [])
    field_rules = event_spec.get("field_rules") or {}
    for field in sorted(required_fields | set(field_rules.keys())):
        rule = field_rules.get(field) or {}
        value = get_path(payload, field)
        required = bool(rule.get("required", field in required_fields))
        allow_empty = bool(rule.get("allow_empty", False))

        if required and value is None:
            checks.append(_check(event_name, "spec_vs_client", "failed", field, "required", None, None, "Required field is missing", event_spec.get("trigger", ""), occurrence))
            continue
        if required and not allow_empty and value in ("", [], {}):
            checks.append(_check(event_name, "spec_vs_client", "failed", field, "non-empty", value, None, "Required field is empty", event_spec.get("trigger", ""), occurrence))
            continue
        if value is None:
            checks.append(_check(event_name, "spec_vs_client", "passed", field, "optional", None, None, "Optional field is absent", event_spec.get("trigger", ""), occurrence))
            continue

        checks.extend(_validate_single_field(event_spec, field, value, rule, occurrence))
    return checks


def _validate_single_field(
    event_spec: Dict[str, Any],
    field: str,
    value: Any,
    rule: Dict[str, Any],
    occurrence: int,
) -> List[Dict[str, Any]]:
    event_name = event_spec.get("event_name")
    trigger = event_spec.get("trigger", "")
    checks: List[Dict[str, Any]] = []

    expected_type = rule.get("type")
    if expected_type:
        checker = TYPE_CHECKERS.get(str(expected_type))
        if not checker:
            checks.append(_check(event_name, "spec_vs_client", "warning", field, f"type={expected_type}", value, None, "Unknown type rule", trigger, occurrence))
        elif not checker(value):
            checks.append(_check(event_name, "spec_vs_client", "failed", field, f"type={expected_type}", value, None, "Field type mismatch", trigger, occurrence))
        else:
            checks.append(_check(event_name, "spec_vs_client", "passed", field, f"type={expected_type}", value, None, "Field type matched", trigger, occurrence))

    if "enum" in rule and value not in rule.get("enum", []):
        checks.append(_check(event_name, "spec_vs_client", "failed", field, f"enum={rule.get('enum')}", value, None, "Field value is outside enum", trigger, occurrence))
    elif "enum" in rule:
        checks.append(_check(event_name, "spec_vs_client", "passed", field, f"enum={rule.get('enum')}", value, None, "Field enum matched", trigger, occurrence))

    if "equals" in rule and value != rule.get("equals"):
        checks.append(_check(event_name, "spec_vs_client", "failed", field, rule.get("equals"), value, None, "Field value mismatch", trigger, occurrence))
    elif "equals" in rule:
        checks.append(_check(event_name, "spec_vs_client", "passed", field, rule.get("equals"), value, None, "Field value matched", trigger, occurrence))

    if "regex" in rule:
        pattern = str(rule.get("regex"))
        if not re.search(pattern, str(value)):
            checks.append(_check(event_name, "spec_vs_client", "failed", field, f"regex={pattern}", value, None, "Field regex mismatch", trigger, occurrence))
        else:
            checks.append(_check(event_name, "spec_vs_client", "passed", field, f"regex={pattern}", value, None, "Field regex matched", trigger, occurrence))

    if not checks:
        checks.append(_check(event_name, "spec_vs_client", "passed", field, "present", value, None, "Field is present", trigger, occurrence))
    return checks


def _validate_db_landing(
    event_spec: Dict[str, Any],
    payload: Dict[str, Any],
    db_config: Dict[str, Any] | None,
    db_timeout: int,
    occurrence: int = 1,
) -> List[Dict[str, Any]]:
    event_name = event_spec.get("event_name")
    db_spec = event_spec.get("db") or {}
    if not db_spec.get("enabled"):
        return []
    if not db_config:
        return [_check(event_name, "client_vs_db", "warning", "database", "db_config", None, None, "DB landing check skipped because db config is not provided", event_spec.get("trigger", ""), occurrence)]
    try:
        row = find_landing_record(db_config, event_spec, payload, timeout_seconds=db_timeout)
    except Exception as exc:
        return [_check(event_name, "client_vs_db", "failed", "database", "query succeeds", None, None, f"DB query failed: {exc}", event_spec.get("trigger", ""), occurrence)]
    if not row:
        return [_check(event_name, "client_vs_db", "failed", "database", "landing record exists", None, None, "Database landing record not found", event_spec.get("trigger", ""), occurrence)]

    checks = [_check(event_name, "client_vs_db", "passed", "database", "landing record exists", "found", "found", "Database landing record found", event_spec.get("trigger", ""), occurrence)]
    mapping = db_spec.get("field_mapping") or {}
    for source_field, target_field in mapping.items():
        client_value = event_name if source_field == "event_name" else get_path(payload, source_field)
        db_value = row.get(target_field)
        if str(client_value) != str(db_value):
            checks.append(_check(event_name, "client_vs_db", "failed", source_field, client_value, client_value, db_value, "Database value differs from client upload", event_spec.get("trigger", ""), occurrence))
        else:
            checks.append(_check(event_name, "client_vs_db", "passed", source_field, client_value, client_value, db_value, "Database value matches client upload", event_spec.get("trigger", ""), occurrence))
    return checks


def _validate_unknown_events(grouped: Dict[str, List[Dict[str, Any]]], events_by_name: Dict[str, Dict[str, Any]]) -> List[Dict[str, Any]]:
    checks = []
    for event_name, rows in grouped.items():
        if event_name in events_by_name:
            continue
        checks.append(_check(event_name, "spec_vs_client", "warning", "event", "declared in spec", f"{len(rows)} upload(s)", None, "Captured event is not declared in spec", ""))
    return checks


def _event_stage_passed(checks: List[Dict[str, Any]], event_name: str, occurrence: int) -> bool:
    relevant = [
        check for check in checks
        if check["event_name"] == event_name
        and check["stage"] == "spec_vs_client"
        and check.get("occurrence") == occurrence
    ]
    return not any(check["status"] == "failed" for check in relevant)


def _check(
    event_name: str,
    stage: str,
    status: str,
    field: str,
    expected: Any,
    actual: Any,
    db_value: Any,
    reason: str,
    trigger: str,
    occurrence: int = 1,
) -> Dict[str, Any]:
    return {
        "event_name": event_name,
        "trigger": trigger,
        "occurrence": occurrence,
        "stage": stage,
        "status": status,
        "field": field,
        "expected": expected,
        "actual": actual,
        "db_value": db_value,
        "reason": reason,
    }


def _summary(checks: List[Dict[str, Any]]) -> Dict[str, int]:
    return {
        "total_checks": len(checks),
        "passed": sum(1 for check in checks if check["status"] == "passed"),
        "failed": sum(1 for check in checks if check["status"] == "failed"),
        "warnings": sum(1 for check in checks if check["status"] == "warning"),
    }


if __name__ == "__main__":
    sys.exit(main())
