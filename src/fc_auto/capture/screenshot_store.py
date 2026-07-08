from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path
import re
import struct
import zlib

from fc_auto.capture.image_frame import ImageFrame


class ScreenshotStoreError(RuntimeError):
    """Raised when a screenshot cannot be saved."""


class ScreenshotStore:
    def __init__(
        self,
        output_dir: Path | str = Path("data/screenshots"),
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.output_dir = Path(output_dir)
        self._clock = clock or (lambda: datetime.now(timezone.utc))

    def save(
        self,
        frame: ImageFrame,
        category: str | None = None,
        workflow_run_id: int | str | None = None,
        region_name: str | None = None,
    ) -> Path:
        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)
            path = self._next_available_path(
                self._build_file_stem(
                    category=category,
                    workflow_run_id=workflow_run_id,
                    region_name=region_name,
                )
            )
            path.write_bytes(self._encode_png(frame))
            return path
        except ScreenshotStoreError:
            raise
        except Exception as exc:
            raise ScreenshotStoreError("Unable to save screenshot.") from exc

    def _build_file_stem(
        self,
        category: str | None,
        workflow_run_id: int | str | None,
        region_name: str | None,
    ) -> str:
        parts = [self._timestamp_slug(self._clock())]
        if category:
            parts.append(self._safe_slug(category))
        if workflow_run_id is not None:
            parts.append(f"run-{self._safe_slug(str(workflow_run_id))}")
        if region_name:
            parts.append(self._safe_slug(region_name))
        return "_".join(part for part in parts if part)

    def _next_available_path(self, file_stem: str) -> Path:
        path = self.output_dir / f"{file_stem}.png"
        if not path.exists():
            return path
        for index in range(1, 1000):
            candidate = self.output_dir / f"{file_stem}_{index:03d}.png"
            if not candidate.exists():
                return candidate
        raise ScreenshotStoreError("Unable to create a unique screenshot filename.")

    def _encode_png(self, frame: ImageFrame) -> bytes:
        png_rows, color_type = self._png_rows(frame)
        raw_scanlines = b"".join(b"\x00" + row for row in png_rows)
        return b"".join(
            (
                b"\x89PNG\r\n\x1a\n",
                self._png_chunk(
                    b"IHDR",
                    struct.pack(">IIBBBBB", frame.width, frame.height, 8, color_type, 0, 0, 0),
                ),
                self._png_chunk(b"IDAT", zlib.compress(raw_scanlines)),
                self._png_chunk(b"IEND", b""),
            )
        )

    def _png_rows(self, frame: ImageFrame) -> tuple[list[bytes], int]:
        pixel_format = frame.pixel_format.upper()
        bytes_per_pixel = self._bytes_per_pixel(pixel_format)
        expected_size = frame.width * frame.height * bytes_per_pixel
        if len(frame.data) != expected_size:
            raise ScreenshotStoreError(
                "ImageFrame data length does not match width, height, and pixel format."
            )

        source_stride = frame.width * bytes_per_pixel
        rows: list[bytes] = []
        for y in range(frame.height):
            source_row = frame.data[y * source_stride : (y + 1) * source_stride]
            rows.append(self._convert_row_for_png(source_row, pixel_format))

        color_type = 6 if pixel_format in {"BGRA", "RGBA"} else 2
        if pixel_format in {"GRAY", "GREY", "L"}:
            color_type = 0
        return rows, color_type

    def _convert_row_for_png(self, row: bytes, pixel_format: str) -> bytes:
        if pixel_format in {"RGBA", "RGB", "GRAY", "GREY", "L"}:
            return row
        if pixel_format == "BGRA":
            converted = bytearray(len(row))
            for index in range(0, len(row), 4):
                converted[index] = row[index + 2]
                converted[index + 1] = row[index + 1]
                converted[index + 2] = row[index]
                converted[index + 3] = row[index + 3]
            return bytes(converted)
        if pixel_format == "BGR":
            converted = bytearray(len(row))
            for index in range(0, len(row), 3):
                converted[index] = row[index + 2]
                converted[index + 1] = row[index + 1]
                converted[index + 2] = row[index]
            return bytes(converted)
        raise ScreenshotStoreError(f"Unsupported pixel format for screenshot save: {pixel_format}.")

    def _bytes_per_pixel(self, pixel_format: str) -> int:
        if pixel_format in {"BGRA", "RGBA"}:
            return 4
        if pixel_format in {"BGR", "RGB"}:
            return 3
        if pixel_format in {"GRAY", "GREY", "L"}:
            return 1
        raise ScreenshotStoreError(f"Unsupported pixel format for screenshot save: {pixel_format}.")

    def _png_chunk(self, chunk_type: bytes, data: bytes) -> bytes:
        checksum = zlib.crc32(chunk_type)
        checksum = zlib.crc32(data, checksum)
        return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", checksum & 0xFFFFFFFF)

    def _timestamp_slug(self, timestamp: datetime) -> str:
        if timestamp.tzinfo is None:
            timestamp = timestamp.replace(tzinfo=timezone.utc)
        return timestamp.astimezone(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")

    def _safe_slug(self, value: str) -> str:
        slug = re.sub(r"[^A-Za-z0-9_.-]+", "-", value.strip())
        return slug.strip(".-_") or "unnamed"
