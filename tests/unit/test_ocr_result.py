from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import unittest

from fc_auto.domain.errors import OcrReadError
from fc_auto.ocr.ocr_result import OcrBoundingBox, OcrResult


def make_result(**overrides: object) -> OcrResult:
    values = {
        "raw_text": "140,000B",
        "normalized_text": "140000",
        "numeric_value": 140000,
        "confidence": 0.91,
        "region_name": "max_price",
        "engine_name": "mock",
        "timestamp": datetime(2026, 7, 8, 10, 45, tzinfo=timezone.utc),
        "screenshot_path": Path("data/screenshots/example.png"),
        "bounding_boxes": (OcrBoundingBox(x=1, y=2, width=3, height=4, text="140,000B", confidence=0.9),),
        "metadata": {"source": "unit_test", "nested": {"keep": True}},
    }
    values.update(overrides)
    return OcrResult(**values)  # type: ignore[arg-type]


class OcrResultTests(unittest.TestCase):
    def test_create_valid_ocr_result(self) -> None:
        result = make_result()

        self.assertEqual(result.raw_text, "140,000B")
        self.assertEqual(result.normalized_text, "140000")
        self.assertEqual(result.numeric_value, 140000)
        self.assertEqual(result.confidence, 0.91)
        self.assertEqual(result.region_name, "max_price")
        self.assertEqual(result.engine_name, "mock")

    def test_confidence_zero_is_valid(self) -> None:
        self.assertEqual(make_result(confidence=0.0).confidence, 0.0)

    def test_confidence_one_is_valid(self) -> None:
        self.assertEqual(make_result(confidence=1.0).confidence, 1.0)

    def test_confidence_below_zero_is_invalid(self) -> None:
        with self.assertRaises(OcrReadError):
            make_result(confidence=-0.01)

    def test_confidence_above_one_is_invalid(self) -> None:
        with self.assertRaises(OcrReadError):
            make_result(confidence=1.01)

    def test_metadata_is_copied_and_not_mutated(self) -> None:
        metadata = {"source": "caller", "nested": {"value": 1}}
        result = make_result(metadata=metadata)

        metadata["source"] = "changed"
        metadata["nested"]["value"] = 99
        result.metadata["nested"]["value"] = 2

        self.assertEqual(result.metadata["source"], "caller")
        self.assertEqual(metadata["nested"]["value"], 99)

    def test_screenshot_path_is_preserved(self) -> None:
        result = make_result(screenshot_path=Path("data/screenshots/ocr.png"))

        self.assertEqual(result.screenshot_path_str, str(Path("data/screenshots/ocr.png")))

    def test_region_name_is_preserved_and_trimmed(self) -> None:
        result = make_result(region_name=" max_price ")

        self.assertEqual(result.region_name, "max_price")

    def test_optional_numeric_value_is_preserved(self) -> None:
        result = make_result(numeric_value=None)

        self.assertIsNone(result.numeric_value)

    def test_to_dict_serializes_result(self) -> None:
        result = make_result()

        data = result.to_dict()

        self.assertEqual(data["raw_text"], "140,000B")
        self.assertEqual(data["normalized_text"], "140000")
        self.assertEqual(data["numeric_value"], 140000)
        self.assertEqual(data["region_name"], "max_price")
        self.assertEqual(data["bounding_boxes"][0]["text"], "140,000B")
        self.assertEqual(data["metadata"]["source"], "unit_test")

    def test_confidence_threshold_helper(self) -> None:
        result = make_result(confidence=0.75)

        self.assertTrue(result.meets_confidence(0.75))
        self.assertFalse(result.meets_confidence(0.76))

    def test_invalid_confidence_threshold_is_rejected(self) -> None:
        with self.assertRaises(OcrReadError):
            make_result().meets_confidence(1.5)

    def test_empty_region_name_is_invalid(self) -> None:
        with self.assertRaises(OcrReadError):
            make_result(region_name=" ")

    def test_empty_raw_text_is_allowed_for_failed_or_blank_ocr(self) -> None:
        result = make_result(raw_text="", normalized_text=None, numeric_value=None, confidence=0.0)

        self.assertEqual(result.raw_text, "")


if __name__ == "__main__":
    unittest.main()
