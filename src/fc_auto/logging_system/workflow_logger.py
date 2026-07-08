from __future__ import annotations

from typing import Any

from fc_auto.domain.enums import LogLevel, WorkflowState
from fc_auto.logging_system.structured_logger import StructuredLogger
from fc_auto.persistence.repositories.workflow_event_repository import WorkflowEventRepository


class WorkflowLogger:
    def __init__(
        self,
        structured_logger: StructuredLogger,
        event_repository: WorkflowEventRepository | None = None,
    ) -> None:
        self.structured_logger = structured_logger
        self.event_repository = event_repository

    def event(
        self,
        workflow_run_id: int,
        event_type: str,
        message: str,
        level: LogLevel = LogLevel.INFO,
        state: WorkflowState | None = None,
        profile_id: int | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> None:
        self.structured_logger.log_event(
            level=level,
            message=message,
            event_type=event_type,
            workflow_run_id=workflow_run_id,
            profile_id=profile_id,
            state=state,
            metadata=metadata,
        )
        if self.event_repository:
            self.event_repository.append_event(
                workflow_run_id=workflow_run_id,
                event_type=event_type,
                level=level,
                message=message,
                state=state,
                metadata=metadata,
            )
