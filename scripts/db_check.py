#!/usr/bin/env python3
"""Database landing lookup helper.

Supports SQLite with stdlib. MySQL is supported when pymysql is installed.
"""

from __future__ import annotations

import sqlite3
import time
from typing import Any, Dict, Optional


def find_landing_record(
    db_config: Dict[str, Any],
    event_spec: Dict[str, Any],
    payload: Dict[str, Any],
    timeout_seconds: int = 0,
    interval_seconds: float = 1.0,
) -> Optional[Dict[str, Any]]:
    deadline = time.time() + max(timeout_seconds, 0)
    while True:
        row = _query_once(db_config, event_spec, payload)
        if row is not None:
            return row
        if time.time() >= deadline:
            return None
        time.sleep(interval_seconds)


def _query_once(
    db_config: Dict[str, Any],
    event_spec: Dict[str, Any],
    payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    db_type = str(db_config.get("type") or "sqlite").lower()
    if db_type == "sqlite":
        return _query_sqlite(db_config, event_spec, payload)
    if db_type == "mysql":
        return _query_mysql(db_config, event_spec, payload)
    raise ValueError(f"Unsupported db type: {db_type}")


def _where_clause(event_spec: Dict[str, Any], payload: Dict[str, Any]) -> tuple[str, list[Any]]:
    db_spec = event_spec.get("db", {})
    mapping = db_spec.get("field_mapping") or {}
    identity_fields = event_spec.get("identity_fields") or ["event_name"]
    clauses = []
    values = []
    for source_field in identity_fields:
        target_field = mapping.get(source_field, source_field)
        if source_field == "event_name":
            source_value = event_spec.get("event_name")
        else:
            source_value = payload.get(source_field)
        if source_value in (None, ""):
            continue
        clauses.append(f"{target_field} = ?")
        values.append(source_value)
    if not clauses:
        raise ValueError(f"No identity fields available for {event_spec.get('event_name')}")
    return " AND ".join(clauses), values


def _query_sqlite(
    db_config: Dict[str, Any],
    event_spec: Dict[str, Any],
    payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    db_spec = event_spec.get("db", {})
    table = db_spec.get("table")
    if not table:
        return None
    where_sql, values = _where_clause(event_spec, payload)
    sql = f"SELECT * FROM {table} WHERE {where_sql} ORDER BY rowid DESC LIMIT 1"
    conn = sqlite3.connect(db_config.get("path") or db_config.get("database"))
    conn.row_factory = sqlite3.Row
    try:
        row = conn.execute(sql, values).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _query_mysql(
    db_config: Dict[str, Any],
    event_spec: Dict[str, Any],
    payload: Dict[str, Any],
) -> Optional[Dict[str, Any]]:
    try:
        import pymysql
    except ImportError as exc:
        raise RuntimeError("MySQL support requires pymysql") from exc
    db_spec = event_spec.get("db", {})
    table = db_spec.get("table")
    if not table:
        return None
    where_sql, values = _where_clause(event_spec, payload)
    where_sql = where_sql.replace("?", "%s")
    sql = f"SELECT * FROM {table} WHERE {where_sql} ORDER BY id DESC LIMIT 1"
    conn = pymysql.connect(
        host=db_config.get("host", "127.0.0.1"),
        port=int(db_config.get("port", 3306)),
        user=db_config.get("user"),
        password=db_config.get("password"),
        database=db_config.get("database"),
        charset=db_config.get("charset", "utf8mb4"),
        cursorclass=pymysql.cursors.DictCursor,
    )
    try:
        with conn.cursor() as cursor:
            cursor.execute(sql, values)
            return cursor.fetchone()
    finally:
        conn.close()

