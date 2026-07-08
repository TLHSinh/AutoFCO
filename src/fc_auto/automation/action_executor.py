from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from time import sleep
from typing import Any

from fc_auto.automation.keyboard_controller import KeyboardController
from fc_auto.automation.mouse_controller import MouseController
from fc_auto.automation.safety_controller import SafetyController
from fc_auto.domain.errors import (
    ActionExecutorError,
    KeyboardControllerError,
    MouseControllerError,
    SafetyControllerError,
)


@dataclass(frozen=True, slots=True)
class ActionResult:
    action: str
    success: bool
    blocked: bool
    dry_run: bool | None
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "success": self.success,
            "blocked": self.blocked,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class ActionExecutor:
    mouse_controller: MouseController
    keyboard_controller: KeyboardController
    safety_controller: SafetyController
    sleeper: Callable[[float], None] = sleep
    clock: Any = field(default_factory=lambda: lambda: datetime.now(timezone.utc))

    def move_to(
        self,
        x: int,
        y: int,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        self._ensure_can_execute("move_to")
        try:
            controller_result = self.mouse_controller.move_to(x, y, metadata=clean_metadata)
        except MouseControllerError as exc:
            raise ActionExecutorError(f"Mouse action move_to failed: {exc}") from exc
        return self._from_controller_result("move_to", controller_result, clean_metadata)

    def click(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        self._ensure_can_execute("click")
        try:
            controller_result = self.mouse_controller.click(
                x,
                y,
                button=button,
                metadata=clean_metadata,
            )
        except MouseControllerError as exc:
            raise ActionExecutorError(f"Mouse action click failed: {exc}") from exc
        return self._from_controller_result("click", controller_result, clean_metadata)

    def press(
        self,
        key: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        self._ensure_can_execute("press")
        try:
            controller_result = self.keyboard_controller.press(key, metadata=clean_metadata)
        except KeyboardControllerError as exc:
            raise ActionExecutorError(f"Keyboard action press failed: {exc}") from exc
        return self._from_controller_result("press", controller_result, clean_metadata)

    def hotkey(
        self,
        *keys: str,
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        self._ensure_can_execute("hotkey")
        try:
            controller_result = self.keyboard_controller.hotkey(*keys, metadata=clean_metadata)
        except KeyboardControllerError as exc:
            raise ActionExecutorError(f"Keyboard action hotkey failed: {exc}") from exc
        return self._from_controller_result("hotkey", controller_result, clean_metadata)

    def type_text(
        self,
        text: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        self._ensure_can_execute("type_text")
        try:
            controller_result = self.keyboard_controller.type_text(text, metadata=clean_metadata)
        except KeyboardControllerError as exc:
            raise ActionExecutorError(f"Keyboard action type_text failed: {exc}") from exc
        return self._from_controller_result("type_text", controller_result, clean_metadata)

    def delay(
        self,
        seconds: float,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> ActionResult:
        clean_metadata = self._copy_metadata(metadata)
        self._ensure_can_execute("delay")
        clean_seconds = self._validate_delay(seconds)
        try:
            self.sleeper(clean_seconds)
        except Exception as exc:
            raise ActionExecutorError(f"Delay action failed: {exc}") from exc

        result_metadata = deepcopy(clean_metadata)
        result_metadata["seconds"] = clean_seconds
        return ActionResult(
            action="delay",
            success=True,
            blocked=False,
            dry_run=None,
            timestamp=self.clock(),
            metadata=result_metadata,
        )

    def _ensure_can_execute(self, action: str) -> None:
        try:
            allowed = self.safety_controller.can_execute_action()
        except SafetyControllerError as exc:
            raise ActionExecutorError(f"Safety check failed for {action}: {exc}") from exc
        if not allowed:
            raise ActionExecutorError(f"Action {action} blocked by safety controller.")

    def _from_controller_result(
        self,
        action: str,
        controller_result: Any,
        metadata: dict[str, Any],
    ) -> ActionResult:
        dry_run = getattr(controller_result, "dry_run", None)
        result_metadata = deepcopy(metadata)
        if hasattr(controller_result, "to_dict"):
            result_metadata["controller_result"] = controller_result.to_dict()
        return ActionResult(
            action=action,
            success=True,
            blocked=False,
            dry_run=dry_run,
            timestamp=self.clock(),
            metadata=result_metadata,
        )

    def _copy_metadata(self, metadata: dict[str, Any] | None) -> dict[str, Any]:
        return deepcopy(metadata) if metadata is not None else {}

    def _validate_delay(self, seconds: float) -> float:
        if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
            raise ActionExecutorError("Delay seconds must be a number.")
        if seconds < 0:
            raise ActionExecutorError("Delay seconds cannot be negative.")
        return float(seconds)
