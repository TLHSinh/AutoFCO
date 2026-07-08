from __future__ import annotations

from collections.abc import Mapping
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.screen_capture_service import ScreenCaptureError, ScreenCaptureService
from fc_auto.domain.value_objects import Region


class RegionCaptureError(ValueError):
    """Raised when a region cannot be captured safely."""


@dataclass(frozen=True, slots=True)
class CaptureRegion:
    name: str
    x: int
    y: int
    width: int
    height: int

    @property
    def right(self) -> int:
        return self.x + self.width

    @property
    def bottom(self) -> int:
        return self.y + self.height

    def as_metadata(self) -> dict[str, int | str]:
        return {
            "name": self.name,
            "x": self.x,
            "y": self.y,
            "width": self.width,
            "height": self.height,
        }


class RegionCaptureService:
    def __init__(self, screen_capture_service: ScreenCaptureService | None = None) -> None:
        self.screen_capture_service = screen_capture_service or ScreenCaptureService()

    def crop_frame(self, frame: ImageFrame, region: Region | Mapping[str, Any]) -> ImageFrame:
        capture_region = self._normalize_region(region)
        self._validate_region_bounds(frame, capture_region)
        bytes_per_pixel = self._bytes_per_pixel(frame.pixel_format)
        expected_size = frame.width * frame.height * bytes_per_pixel
        if len(frame.data) < expected_size:
            raise RegionCaptureError("Source frame data is smaller than expected for its dimensions.")

        cropped_rows: list[bytes] = []
        source_stride = frame.width * bytes_per_pixel
        crop_stride = capture_region.width * bytes_per_pixel
        x_offset = capture_region.x * bytes_per_pixel

        for row in range(capture_region.y, capture_region.bottom):
            row_start = (row * source_stride) + x_offset
            cropped_rows.append(frame.data[row_start : row_start + crop_stride])

        return ImageFrame(
            data=b"".join(cropped_rows),
            width=capture_region.width,
            height=capture_region.height,
            timestamp=frame.timestamp,
            pixel_format=frame.pixel_format,
            metadata=self._build_metadata(frame, capture_region),
        )

    def capture_region_from_screen(
        self,
        region: Region | Mapping[str, Any],
        monitor_index: int | None = None,
    ) -> ImageFrame:
        try:
            source_frame = (
                self.screen_capture_service.capture_full_screen()
                if monitor_index is None
                else self.screen_capture_service.capture_monitor(monitor_index)
            )
        except Exception as exc:
            raise RegionCaptureError("Unable to capture source frame for region.") from exc
        return self.crop_frame(source_frame, region)

    def _normalize_region(self, region: Region | Mapping[str, Any]) -> CaptureRegion:
        if isinstance(region, Region):
            return CaptureRegion(
                name=region.name,
                x=region.x,
                y=region.y,
                width=region.width,
                height=region.height,
            )
        try:
            return CaptureRegion(
                name=str(region["name"]),
                x=int(region["x"]),
                y=int(region["y"]),
                width=int(region["width"]),
                height=int(region["height"]),
            )
        except KeyError as exc:
            raise RegionCaptureError(f"Region is missing required field: {exc.args[0]}.") from exc
        except (TypeError, ValueError) as exc:
            raise RegionCaptureError("Region coordinates must be integer values.") from exc

    def _validate_region_bounds(self, frame: ImageFrame, region: CaptureRegion) -> None:
        if not region.name:
            raise RegionCaptureError("Region name is required.")
        if region.x < 0 or region.y < 0:
            raise RegionCaptureError("Region x and y must be non-negative.")
        if region.width < 1 or region.height < 1:
            raise RegionCaptureError("Region width and height must be greater than zero.")
        if region.right > frame.width:
            raise RegionCaptureError("Region exceeds source frame width.")
        if region.bottom > frame.height:
            raise RegionCaptureError("Region exceeds source frame height.")

    def _bytes_per_pixel(self, pixel_format: str) -> int:
        normalized = pixel_format.upper()
        if normalized in {"BGRA", "RGBA"}:
            return 4
        if normalized in {"BGR", "RGB"}:
            return 3
        if normalized in {"GRAY", "GREY", "L"}:
            return 1
        raise RegionCaptureError(f"Unsupported pixel format for region crop: {pixel_format}.")

    def _build_metadata(self, frame: ImageFrame, region: CaptureRegion) -> dict[str, Any]:
        return {
            **deepcopy(frame.metadata),
            "source_frame": {
                "width": frame.width,
                "height": frame.height,
                "timestamp": self._serialize_timestamp(frame.timestamp),
                "pixel_format": frame.pixel_format,
                "metadata": deepcopy(frame.metadata),
            },
            "region": region.as_metadata(),
        }

    def _serialize_timestamp(self, timestamp: datetime) -> str:
        if timestamp.tzinfo is None:
            return timestamp.replace(tzinfo=timezone.utc).isoformat()
        return timestamp.isoformat()
