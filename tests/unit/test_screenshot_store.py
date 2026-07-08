from __future__ import annotations

from datetime import datetime, timezone
from tempfile import TemporaryDirectory
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.screenshot_store import ScreenshotStore, ScreenshotStoreError


def fixed_now() -> datetime:
    return datetime(2026, 7, 8, 10, 30, 15, 123456, tzinfo=timezone.utc)


def make_frame(metadata: dict[str, object] | None = None) -> ImageFrame:
    return ImageFrame(
        data=bytes(
            (
                0,
                0,
                255,
                255,
                0,
                255,
                0,
                255,
                255,
                0,
                0,
                255,
                255,
                255,
                255,
                255,
            )
        ),
        width=2,
        height=2,
        pixel_format="BGRA",
        timestamp=fixed_now(),
        metadata=metadata or {"source": "unit_test"},
    )


class ScreenshotStoreTests(unittest.TestCase):
    def test_save_valid_frame_to_temporary_directory(self) -> None:
        with TemporaryDirectory() as tmp:
            path = ScreenshotStore(tmp, clock=fixed_now).save(make_frame())

            self.assertTrue(path.exists())
            self.assertEqual(path.suffix, ".png")
            self.assertEqual(path.read_bytes()[:8], b"\x89PNG\r\n\x1a\n")

    def test_parent_directory_is_created(self) -> None:
        with TemporaryDirectory() as tmp:
            nested_dir = f"{tmp}/nested/screenshots"

            path = ScreenshotStore(nested_dir, clock=fixed_now).save(make_frame())

            self.assertTrue(path.exists())

    def test_filename_includes_timestamp_category_region_and_workflow_id(self) -> None:
        with TemporaryDirectory() as tmp:
            path = ScreenshotStore(tmp, clock=fixed_now).save(
                make_frame(),
                category="error",
                workflow_run_id=42,
                region_name="max_price",
            )

            self.assertIn("20260708T103015123456Z", path.name)
            self.assertIn("error", path.name)
            self.assertIn("run-42", path.name)
            self.assertIn("max_price", path.name)

    def test_existing_file_is_not_overwritten(self) -> None:
        with TemporaryDirectory() as tmp:
            store = ScreenshotStore(tmp, clock=fixed_now)

            first = store.save(make_frame(), category="debug")
            second = store.save(make_frame(), category="debug")

            self.assertNotEqual(first, second)
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())
            self.assertTrue(second.stem.endswith("_001"))

    def test_invalid_frame_data_raises_store_error(self) -> None:
        frame = ImageFrame(data=b"short", width=2, height=2, pixel_format="BGRA")

        with TemporaryDirectory() as tmp:
            with self.assertRaises(ScreenshotStoreError):
                ScreenshotStore(tmp, clock=fixed_now).save(frame)

    def test_unsupported_pixel_format_raises_store_error(self) -> None:
        frame = ImageFrame(data=b"abcd", width=1, height=1, pixel_format="XYZ")

        with TemporaryDirectory() as tmp:
            with self.assertRaises(ScreenshotStoreError):
                ScreenshotStore(tmp, clock=fixed_now).save(frame)

    def test_source_frame_metadata_is_not_mutated(self) -> None:
        metadata = {"source": "unit_test", "nested": {"keep": True}}
        frame = make_frame(metadata)
        before = dict(frame.metadata)

        with TemporaryDirectory() as tmp:
            ScreenshotStore(tmp, clock=fixed_now).save(
                frame,
                category="region",
                workflow_run_id=7,
                region_name="favorite_list",
            )

        self.assertEqual(frame.metadata, before)
        self.assertEqual(frame.metadata["nested"], {"keep": True})


if __name__ == "__main__":
    unittest.main()
