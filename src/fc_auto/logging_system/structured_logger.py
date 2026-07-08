from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from logging.handlers import RotatingFileHandler
from typing import Any

from fc_auto.domain.enums import LogLevel, WorkflowState
from fc_auto.logging_system.log_config import LogConfig


class JsonLineFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "message": record.getMessage(),
        }
        for field in ("workflow_run_id", "profile_id", "state", "event_type", "metadata"):
            if hasattr(record, field):
                payload[field] = getattr(record, field)
        return json.dumps(payload, sort_keys=True)


class StructuredLogger:
    def __init__(self, name: str = "fc_auto", config: LogConfig | None = None) -> None:
        self.config = config or LogConfig()
        self.logger = logging.getLogger(name)
        self.logger.setLevel(getattr(logging, self.config.level.upper(), logging.INFO))
        self.logger.propagate = False
        self._configure_handlers()

    def log_event(
        self,
        level: LogLevel,
        message: str,
        event_type: str | None = None,
        workflow_run_id: int | None = None,
        profile_id: int | None = None,
        state: WorkflowState | str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        extra = {
            "workflow_run_id": workflow_run_id,
            "profile_id": profile_id,
            "state": state.value if isinstance(state, WorkflowState) else state,
            "event_type": event_type,
            "metadata": metadata or {},
        }
        self.logger.log(getattr(logging, level.value), message, extra=extra)

    def _configure_handlers(self) -> None:
        if self.logger.handlers:
            return
        self.config.log_dir.mkdir(parents=True, exist_ok=True)
        formatter = JsonLineFormatter()

        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        self.logger.addHandler(console_handler)

        file_handler = RotatingFileHandler(
            self.config.log_path,
            maxBytes=1_000_000,
            backupCount=3,
            encoding="utf-8",
        )
        file_handler.setFormatter(formatter)
        self.logger.addHandler(file_handler)

    def close(self) -> None:
        for handler in list(self.logger.handlers):
            handler.flush()
            handler.close()
            self.logger.removeHandler(handler)
