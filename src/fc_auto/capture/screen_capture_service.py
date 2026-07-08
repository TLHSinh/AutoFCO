from __future__ import annotations

from collections.abc import Callable, Sequence
from datetime import datetime, timezone
from typing import Any, Protocol

from fc_auto.capture.image_frame import ImageFrame


class CaptureBackend(Protocol):
    monitors: Sequence[dict[str, int]]

    def __enter__(self) -> "CaptureBackend":
        ...

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> None:
        ...

    def grab(self, monitor: dict[str, int]) -> Any:
        ...


class ScreenCaptureError(RuntimeError):
    """Raised when screen capture cannot be completed."""


def _create_mss_backend() -> CaptureBackend:
    try:
        import mss  # type: ignore[import-not-found]
    except ModuleNotFoundError as exc:
        raise ScreenCaptureError("MSS is not installed. Install project dependencies first.") from exc
    return mss.mss()


class ScreenCaptureService:
    def __init__(self, backend_factory: Callable[[], CaptureBackend] | None = None) -> None:
        self._backend_factory = backend_factory or _create_mss_backend

    def list_monitors(self) -> list[dict[str, int]]:
        with self._open_backend() as backend:
            return [dict(monitor) for monitor in backend.monitors]

    def capture_full_screen(self) -> ImageFrame:
        return self._capture_monitor_by_index(0, source="full_screen")

    def capture_monitor(self, monitor_index: int) -> ImageFrame:
        if monitor_index < 1:
            raise ValueError("Monitor index must be 1 or greater. Use capture_full_screen for index 0.")
        return self._capture_monitor_by_index(monitor_index, source="monitor")

    def _capture_monitor_by_index(self, monitor_index: int, source: str) -> ImageFrame:
        with self._open_backend() as backend:
            monitors = backend.monitors
            if monitor_index >= len(monitors):
                raise ScreenCaptureError(f"Monitor index {monitor_index} is not available.")
            monitor = dict(monitors[monitor_index])
            try:
                screenshot = backend.grab(monitor)
            except Exception as exc:
                raise ScreenCaptureError("Screen capture backend failed.") from exc
            return self._frame_from_screenshot(
                screenshot=screenshot,
                monitor=monitor,
                monitor_index=monitor_index,
                source=source,
            )

    def _open_backend(self) -> CaptureBackend:
        try:
            return self._backend_factory()
        except ScreenCaptureError:
            raise
        except Exception as exc:
            raise ScreenCaptureError("Unable to initialize screen capture backend.") from exc

    def _frame_from_screenshot(
        self,
        screenshot: Any,
        monitor: dict[str, int],
        monitor_index: int,
        source: str,
    ) -> ImageFrame:
        width = int(getattr(screenshot, "width", monitor.get("width", 0)))
        height = int(getattr(screenshot, "height", monitor.get("height", 0)))
        raw_data = getattr(screenshot, "bgra", None)
        if raw_data is None:
            raw_data = getattr(screenshot, "raw", None)
        if raw_data is None:
            raise ScreenCaptureError("Capture backend returned screenshot without image bytes.")

        return ImageFrame(
            data=bytes(raw_data),
            width=width,
            height=height,
            timestamp=datetime.now(timezone.utc),
            pixel_format="BGRA",
            metadata={
                "source": source,
                "monitor_index": monitor_index,
                "monitor": monitor,
            },
        )
