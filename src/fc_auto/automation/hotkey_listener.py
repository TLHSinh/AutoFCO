from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Protocol

from fc_auto.domain.errors import HotkeyListenerError


HotkeyCallback = Callable[[], None]


class HotkeyBackend(Protocol):
    def register_hotkey(self, hotkey: str, callback: HotkeyCallback, action: str) -> None:
        """Register a hotkey callback with the backend."""

    def start(self) -> None:
        """Start listening for hotkeys."""

    def stop(self) -> None:
        """Stop listening for hotkeys."""


@dataclass(frozen=True, slots=True)
class HotkeyRegistration:
    action: str
    hotkey: str
    dry_run: bool
    timestamp: datetime
    metadata: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        object.__setattr__(self, "metadata", deepcopy(self.metadata))

    def to_dict(self) -> dict[str, Any]:
        return {
            "action": self.action,
            "hotkey": self.hotkey,
            "dry_run": self.dry_run,
            "timestamp": self.timestamp.isoformat(),
            "metadata": deepcopy(self.metadata),
        }


@dataclass(slots=True)
class HotkeyListener:
    backend: HotkeyBackend | None = None
    dry_run: bool = True
    clock: Any = field(default_factory=lambda: lambda: datetime.now(timezone.utc))
    _registrations: dict[str, HotkeyRegistration] = field(default_factory=dict, init=False)
    _callbacks: dict[str, HotkeyCallback] = field(default_factory=dict, init=False)
    _started: bool = field(default=False, init=False)

    @property
    def registrations(self) -> tuple[HotkeyRegistration, ...]:
        return tuple(self._registrations.values())

    @property
    def is_started(self) -> bool:
        return self._started

    def register_hotkey(
        self,
        action: str,
        hotkey: str,
        callback: HotkeyCallback,
        *,
        metadata: dict[str, Any] | None = None,
    ) -> HotkeyRegistration:
        clean_action = self._validate_action(action)
        clean_hotkey = self._validate_hotkey(hotkey)
        if not callable(callback):
            raise HotkeyListenerError("Hotkey callback is required.")

        registration = HotkeyRegistration(
            action=clean_action,
            hotkey=clean_hotkey,
            dry_run=self.dry_run,
            timestamp=self.clock(),
            metadata=metadata or {},
        )

        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.register_hotkey(clean_hotkey, callback, clean_action)
            except Exception as exc:
                raise HotkeyListenerError(f"Hotkey registration failed: {exc}") from exc

        self._registrations[clean_action] = registration
        self._callbacks[clean_action] = callback
        return registration

    def start(self) -> None:
        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.start()
            except Exception as exc:
                raise HotkeyListenerError(f"Hotkey listener start failed: {exc}") from exc
        self._started = True

    def stop(self) -> None:
        if not self.dry_run:
            backend = self._require_backend()
            try:
                backend.stop()
            except Exception as exc:
                raise HotkeyListenerError(f"Hotkey listener stop failed: {exc}") from exc
        self._started = False

    def simulate_hotkey(self, action: str) -> None:
        clean_action = self._validate_action(action)
        callback = self._callbacks.get(clean_action)
        if callback is None:
            raise HotkeyListenerError(f"No hotkey registered for action: {clean_action}.")
        callback()

    def _require_backend(self) -> HotkeyBackend:
        if self.backend is None:
            raise HotkeyListenerError(
                "HotkeyListener requires an injected backend when dry_run is disabled."
            )
        return self.backend

    def _validate_action(self, action: str) -> str:
        if not isinstance(action, str) or not action.strip():
            raise HotkeyListenerError("Hotkey action is required.")
        return action.strip().lower()

    def _validate_hotkey(self, hotkey: str) -> str:
        if not isinstance(hotkey, str) or not hotkey.strip():
            raise HotkeyListenerError("Hotkey value is required.")
        parts = [part.strip().lower() for part in hotkey.split("+")]
        if any(not part for part in parts):
            raise HotkeyListenerError("Hotkey cannot contain empty key names.")
        return "+".join(parts)
