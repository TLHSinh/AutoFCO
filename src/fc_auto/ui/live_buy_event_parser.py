from __future__ import annotations

from dataclasses import dataclass, field
import json
import re
from typing import Any


_EVENT_PATTERN = re.compile(
    r"^\[(?P<time>\d{2}:\d{2}:\d{2}(?:\.\d{3})?)\]\s+"
    r"(?P<event>[A-Z][A-Z0-9_]*)"
    r"(?:\s+-\s+(?P<message>.*))?$"
)
_STATUS_PATTERN = re.compile(r"^Status:\s*(?P<status>[^;]+)(?P<rest>.*)$", re.IGNORECASE)
_KEY_VALUE_PATTERN = re.compile(
    r"(?P<key>[A-Za-z_][A-Za-z0-9_]*)=(?P<value>[^;\s]+|\"[^\"]*\"|'[^']*')"
)


@dataclass(frozen=True, slots=True)
class ParsedLiveBuyEvent:
    raw_line: str
    event_time: str | None
    event_name: str
    message: str
    target: str | None = None
    status: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_line": self.raw_line,
            "event_time": self.event_time,
            "event_name": self.event_name,
            "message": self.message,
            "target": self.target,
            "status": self.status,
            "metadata": dict(self.metadata),
        }


class LiveBuyEventParser:
    def parse_line(self, line: str) -> ParsedLiveBuyEvent | None:
        text = line.strip()
        if not text:
            return None
        structured = self._parse_json_line(text)
        if structured is not None:
            return structured
        match = _EVENT_PATTERN.match(text)
        if match:
            message = match.group("message") or ""
            metadata = self._metadata(message)
            return ParsedLiveBuyEvent(
                raw_line=text,
                event_time=match.group("time"),
                event_name=match.group("event"),
                message=message,
                target=self._target(metadata, message),
                status=str(metadata.get("status")) if metadata.get("status") else None,
                metadata=metadata,
            )
        status_match = _STATUS_PATTERN.match(text)
        if status_match:
            metadata = self._metadata(status_match.group("rest"))
            status = status_match.group("status").strip()
            metadata["status"] = status
            return ParsedLiveBuyEvent(
                raw_line=text,
                event_time=None,
                event_name="STATUS",
                message=text,
                status=status,
                metadata=metadata,
            )
        if text.startswith(("ERROR", "NOT_READY")):
            event_name = "ERROR" if text.startswith("ERROR") else "NOT_READY"
            return ParsedLiveBuyEvent(text, None, event_name, text, status=event_name)
        return None

    def _parse_json_line(self, text: str) -> ParsedLiveBuyEvent | None:
        if not text.startswith("{"):
            return None
        try:
            payload = json.loads(text)
        except json.JSONDecodeError:
            return None
        if not isinstance(payload, dict):
            return None
        event_name = str(payload.get("event_type") or payload.get("event") or "STRUCTURED_EVENT")
        metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
        message = str(payload.get("message") or "")
        target = payload.get("target_id") or metadata.get("target_id")
        status = payload.get("status") or metadata.get("status")
        return ParsedLiveBuyEvent(
            raw_line=text,
            event_time=str(payload.get("timestamp") or "") or None,
            event_name=event_name,
            message=message,
            target=str(target) if target is not None else None,
            status=str(status) if status is not None else None,
            metadata={**metadata, **{k: v for k, v in payload.items() if k != "metadata"}},
        )

    def _metadata(self, message: str) -> dict[str, Any]:
        metadata: dict[str, Any] = {}
        for match in _KEY_VALUE_PATTERN.finditer(message):
            value = match.group("value").strip("\"'")
            metadata[match.group("key")] = self._coerce(value)
        return metadata

    def _target(self, metadata: dict[str, Any], message: str) -> str | None:
        target = metadata.get("target_id") or metadata.get("target")
        if target is not None:
            return str(target)
        semantic = re.search(r"\b(?:favorite|buy|sell)\.[A-Za-z0-9_.]+", message)
        return semantic.group(0) if semantic else None

    def _coerce(self, value: str) -> Any:
        lowered = value.lower()
        if lowered in {"true", "false"}:
            return lowered == "true"
        try:
            return int(value)
        except ValueError:
            pass
        try:
            return float(value)
        except ValueError:
            return value
