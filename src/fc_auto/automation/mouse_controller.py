from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from fc_auto.domain.errors import MouseControllerError


VALID_MOUSE_BUTTONS = frozenset({"left", "right", "middle"})


class MouseBackend(Protocol):
    def move_to(self, x: int, y: int) -> None:
        """Move the mouse pointer to the given screen coordinate."""

    def click(self, x: int, y: int, button: str) -> None:
        """Click the given button at the given screen coordinate."""


@dataclass(frozen=True, slots=True)
class MouseActionResult:
    action: str
    x: int
    y: int
    button: str | None
    dry_run: bool
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "x": self.x,
            "y": self.y,
            "button": self.button,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class MouseController:
    backend: MouseBackend | None = None
    dry_run: bool = True
    clock: Any = field(default_factory=lambda: lambda: datetime.now(timezone.utc))
    _actions: list[MouseActionResult] = field(default_factory=list, init=False)

    @property
    def actions(self) -> tuple[MouseActionResult, ...]:
        return tuple(self._actions)

    def move_to(
        self,
        x: int,
        y: int,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> MouseActionResult:
        clean_x, clean_y = self._validate_coordinates(x, y)
        result = self._make_result("move_to", clean_x, clean_y, None, metadata)

        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.move_to(clean_x, clean_y)
            except Exception as exc:
                raise MouseControllerError(f"Mouse move failed: {exc}") from exc

        self._actions.append(result)
        return result

    def click(
        self,
        x: int,
        y: int,
        *,
        button: str = "left",
        metadata: dict[str, Any] | None = None,
    ) -> MouseActionResult:
        clean_x, clean_y = self._validate_coordinates(x, y)
        clean_button = self._validate_button(button)
        result = self._make_result("click", clean_x, clean_y, clean_button, metadata)

        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.click(clean_x, clean_y, clean_button)
            except Exception as exc:
                raise MouseControllerError(f"Mouse click failed: {exc}") from exc

        self._actions.append(result)
        return result

    def _make_result(
        self,
        action: str,
        x: int,
        y: int,
        button: str | None,
        metadata: dict[str, Any] | None,
    ) -> MouseActionResult:
        return MouseActionResult(
            action=action,
            x=x,
            y=y,
            button=button,
            dry_run=self.dry_run,
            timestamp=self.clock(),
            metadata=metadata or {},
        )

    def _require_backend(self) -> MouseBackend:
        if self.backend is None:
            raise MouseControllerError(
                "MouseController requires an injected backend when dry_run is disabled."
            )
        return self.backend

    def _validate_coordinates(self, x: int, y: int) -> tuple[int, int]:
        if not isinstance(x, int) or isinstance(x, bool):
            raise MouseControllerError("Mouse x coordinate must be an integer.")
        if not isinstance(y, int) or isinstance(y, bool):
            raise MouseControllerError("Mouse y coordinate must be an integer.")
        if x < 0:
            raise MouseControllerError("Mouse x coordinate cannot be negative.")
        if y < 0:
            raise MouseControllerError("Mouse y coordinate cannot be negative.")
        return x, y

    def _validate_button(self, button: str) -> str:
        if not isinstance(button, str) or not button.strip():
            raise MouseControllerError("Mouse button is required.")
        clean_button = button.strip().lower()
        if clean_button not in VALID_MOUSE_BUTTONS:
            allowed = ", ".join(sorted(VALID_MOUSE_BUTTONS))
            raise MouseControllerError(f"Mouse button must be one of: {allowed}.")
        return clean_button
