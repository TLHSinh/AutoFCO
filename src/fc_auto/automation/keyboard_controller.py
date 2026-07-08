from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from fc_auto.domain.errors import KeyboardControllerError


class KeyboardBackend(Protocol):
    def press(self, key: str) -> None:
        """Press a single key."""

    def hotkey(self, keys: tuple[str, ...]) -> None:
        """Press a key combination."""

    def type_text(self, text: str) -> None:
        """Type text."""


@dataclass(frozen=True, slots=True)
class KeyboardActionResult:
    action: str
    keys: tuple[str, ...]
    text: str | None
    dry_run: bool
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "keys": list(self.keys),
            "text": self.text,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class KeyboardController:
    backend: KeyboardBackend | None = None
    dry_run: bool = True
    clock: Any = field(default_factory=lambda: lambda: datetime.now(timezone.utc))
    _actions: list[KeyboardActionResult] = field(default_factory=list, init=False)

    @property
    def actions(self) -> tuple[KeyboardActionResult, ...]:
        return tuple(self._actions)

    def press(
        self,
        key: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> KeyboardActionResult:
        clean_key = self._validate_key(key)
        result = self._make_result("press", (clean_key,), None, metadata)

        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.press(clean_key)
            except Exception as exc:
                raise KeyboardControllerError(f"Keyboard press failed: {exc}") from exc

        self._actions.append(result)
        return result

    def hotkey(
        self,
        *keys: str,
        metadata: dict[str, Any] | None = None,
    ) -> KeyboardActionResult:
        clean_keys = self._validate_hotkey(keys)
        result = self._make_result("hotkey", clean_keys, None, metadata)

        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.hotkey(clean_keys)
            except Exception as exc:
                raise KeyboardControllerError(f"Keyboard hotkey failed: {exc}") from exc

        self._actions.append(result)
        return result

    def type_text(
        self,
        text: str,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> KeyboardActionResult:
        clean_text = self._validate_text(text)
        result = self._make_result("type_text", (), clean_text, metadata)

        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.type_text(clean_text)
            except Exception as exc:
                raise KeyboardControllerError(f"Keyboard type_text failed: {exc}") from exc

        self._actions.append(result)
        return result

    def _make_result(
        self,
        action: str,
        keys: tuple[str, ...],
        text: str | None,
        metadata: dict[str, Any] | None,
    ) -> KeyboardActionResult:
        return KeyboardActionResult(
            action=action,
            keys=keys,
            text=text,
            dry_run=self.dry_run,
            timestamp=self.clock(),
            metadata=metadata or {},
        )

    def _require_backend(self) -> KeyboardBackend:
        if self.backend is None:
            raise KeyboardControllerError(
                "KeyboardController requires an injected backend when dry_run is disabled."
            )
        return self.backend

    def _validate_key(self, key: str) -> str:
        if not isinstance(key, str) or not key.strip():
            raise KeyboardControllerError("Keyboard key is required.")
        return key.strip().lower()

    def _validate_hotkey(self, keys: tuple[str, ...]) -> tuple[str, ...]:
        if not keys:
            raise KeyboardControllerError("Keyboard hotkey requires at least one key.")
        return tuple(self._validate_key(key) for key in keys)

    def _validate_text(self, text: str) -> str:
        if not isinstance(text, str):
            raise KeyboardControllerError("Keyboard text must be a string.")
        return text
