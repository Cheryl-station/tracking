"""Mitmproxy addon for capturing tracking events.

Usage:
    mitmproxy -s scripts/mitm_addon.py \
      --set tracking_spec=examples/tracking_spec.json \
      --set tracking_out=captured_events.jsonl
"""

from __future__ import annotations

import json
import time
from urllib.parse import parse_qs

try:
    from mitmproxy import ctx, http
except Exception:  # pragma: no cover - lets the file be imported without mitmproxy
    ctx = None
    http = None

from common import append_jsonl, event_index, load_json, normalize_methods


class TrackingCaptureAddon:
    def __init__(self) -> None:
        self.spec_path = ""
        self.out_path = "captured_events.jsonl"
        self.spec = {}
        self.capture = {}
        self.events = {}

    def load(self, loader) -> None:
        loader.add_option("tracking_spec", str, "", "Path to tracking spec JSON")
        loader.add_option("tracking_out", str, "captured_events.jsonl", "Output JSONL path")

    def configure(self, updates) -> None:
        if not ctx:
            return
        self.spec_path = ctx.options.tracking_spec
        self.out_path = ctx.options.tracking_out
        if not self.spec_path:
            ctx.log.warn("tracking_spec is not set; all requests will be ignored")
            return
        self.spec = load_json(self.spec_path)
        self.capture = self.spec.get("capture", {})
        self.events = event_index(self.spec)
        ctx.log.info(f"Loaded tracking spec: {self.spec_path}")

    def request(self, flow: "http.HTTPFlow") -> None:
        if not self.spec:
            return
        if not self._matches_request(flow):
            return
        payload = self._extract_payload(flow)
        event_name = payload.get(self.capture.get("event_field", "event_name"))
        if self.events and event_name not in self.events:
            return
        row = {
            "captured_at": int(time.time()),
            "method": flow.request.method,
            "url": flow.request.pretty_url,
            "host": flow.request.host,
            "path": flow.request.path.split("?", 1)[0],
            "headers": dict(flow.request.headers),
            "payload": payload,
            "event_name": event_name,
        }
        append_jsonl(self.out_path, row)
        if ctx:
            ctx.log.info(f"captured tracking event: {event_name or '<unknown>'}")

    def _matches_request(self, flow: "http.HTTPFlow") -> bool:
        methods = normalize_methods(self.capture.get("methods"))
        if methods and flow.request.method.upper() not in methods:
            return False
        host_contains = self.capture.get("host_contains") or []
        if host_contains and not any(item in flow.request.host for item in host_contains):
            return False
        path = flow.request.path.split("?", 1)[0]
        path_contains = self.capture.get("path_contains") or []
        if path_contains and not any(item in path for item in path_contains):
            return False
        return True

    def _extract_payload(self, flow: "http.HTTPFlow") -> dict:
        payload = {}
        query = parse_qs(flow.request.query.__str__())
        for key, value in query.items():
            payload[key] = value[-1] if isinstance(value, list) and value else value

        content_type = flow.request.headers.get("content-type", "")
        raw_text = flow.request.get_text(strict=False) or ""
        if "application/json" in content_type and raw_text.strip():
            try:
                body = json.loads(raw_text)
                if isinstance(body, dict):
                    payload.update(body)
            except json.JSONDecodeError:
                payload["_raw_body"] = raw_text
        elif raw_text.strip():
            form = parse_qs(raw_text)
            if form:
                for key, value in form.items():
                    payload[key] = value[-1] if isinstance(value, list) and value else value
            else:
                payload["_raw_body"] = raw_text
        return payload


addons = [TrackingCaptureAddon()]
