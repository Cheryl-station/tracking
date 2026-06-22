#!/usr/bin/env python3
"""Shared helpers for SDK tracking validation scripts."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List


def load_json(path: str | Path) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as file:
        return json.load(file)


def write_json(path: str | Path, data: Any) -> None:
    with open(path, "w", encoding="utf-8") as file:
        json.dump(data, file, ensure_ascii=False, indent=2)


def load_jsonl(path: str | Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    with open(path, "r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:
                raise ValueError(f"Invalid JSONL at {path}:{line_number}: {exc}") from exc
    return rows


def append_jsonl(path: str | Path, row: Dict[str, Any]) -> None:
    with open(path, "a", encoding="utf-8") as file:
        file.write(json.dumps(row, ensure_ascii=False) + "\n")


def get_path(data: Dict[str, Any], path: str, default: Any = None) -> Any:
    current: Any = data
    for part in str(path or "").split("."):
        if not part:
            continue
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def normalize_methods(methods: Iterable[str] | None) -> set[str]:
    return {str(item).upper() for item in (methods or []) if str(item or "").strip()}


def event_index(spec: Dict[str, Any]) -> Dict[str, Dict[str, Any]]:
    return {
        str(event.get("event_name")): event
        for event in spec.get("events", [])
        if event.get("event_name")
    }

