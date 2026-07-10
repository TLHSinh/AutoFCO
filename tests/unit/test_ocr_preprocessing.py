from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.ocr_preprocessing import (
    OcrPreprocessor,
    SUPPORTED_OCR_PREPROCESSING_MODES,
    expand_preprocessing_modes,
    normalize_preprocessing_mode,
)


def make_frame() -> ImageFrame:
    return ImageFrame(
        data=bytes(
            [
                0,
                0,
                0,
                255,
                255,
                255,
                255,
                255,
                40,
                80,
                120,
                255,
                200,
                160,
                120,
                255,
            ]
        ),
        width=2,
        height=2,
        pixel_format="RGBA",
        metadata={"source": "unit"},
    )


class OcrPreprocessingTests(unittest.TestCase):
    def test_preprocessing_mode_validation(self) -> None:
        self.assertEqual(normalize_preprocessing_mode("gray"), "grayscale")
        self.assertEqual(normalize_preprocessing_mode("2x"), "scale_2x")
        with self.assertRaisesRegex(SuppliedImageOcrError, "Unsupported"):
            normalize_preprocessing_mode("warp")

    def test_none_preprocessing_returns_equivalent_image(self) -> None:
        frame = make_frame()
        result = OcrPreprocessor().apply(frame, "none")

        self.assertEqual(result.frame.data, frame.data)
        self.assertEqual(result.frame.width, frame.width)
        self.assertEqual(result.frame.height, frame.height)
        self.assertEqual(result.mode, "none")
        self.assertIsNot(result.frame.metadata, frame.metadata)

    def test_grayscale_preprocessing_works(self) -> None:
        result = OcrPreprocessor().apply(make_frame(), "grayscale")

        self.assertEqual(result.frame.pixel_format, "L")
        self.assertEqual(len(result.frame.data), 4)
        self.assertEqual(result.frame.data[0], 0)
        self.assertEqual(result.frame.data[1], 255)

    def test_scale_2x_preprocessing_changes_dimensions(self) -> None:
        result = OcrPreprocessor().apply(make_frame(), "scale_2x")

        self.assertEqual(result.frame.width, 4)
        self.assertEqual(result.frame.height, 4)
        self.assertEqual(result.output_width, 4)
        self.assertEqual(result.output_height, 4)

    def test_scale_3x_preprocessing_changes_dimensions(self) -> None:
        result = OcrPreprocessor().apply(make_frame(), "scale_3x")

        self.assertEqual(result.frame.width, 6)
        self.assertEqual(result.frame.height, 6)

    def test_threshold_preprocessing_is_deterministic(self) -> None:
        result = OcrPreprocessor().apply(make_frame(), "threshold")

        self.assertEqual(result.frame.pixel_format, "L")
        self.assertEqual(set(result.frame.data).issubset({0, 255}), True)

    def test_grayscale_threshold_preprocessing_is_deterministic(self) -> None:
        result = OcrPreprocessor().apply(make_frame(), "grayscale_threshold")

        self.assertEqual(result.frame.pixel_format, "L")
        self.assertEqual(set(result.frame.data).issubset({0, 255}), True)

    def test_expand_preprocessing_modes_for_compare(self) -> None:
        self.assertEqual(expand_preprocessing_modes("none", compare=True), SUPPORTED_OCR_PREPROCESSING_MODES)
        self.assertEqual(expand_preprocessing_modes("all"), SUPPORTED_OCR_PREPROCESSING_MODES)

    def test_result_to_dict_is_stable(self) -> None:
        data = OcrPreprocessor().apply(make_frame(), "grayscale_scale_2x").to_dict()

        self.assertEqual(data["mode"], "grayscale_scale_2x")
        self.assertEqual(data["original_width"], 2)
        self.assertEqual(data["output_width"], 4)
        self.assertEqual(data["pixel_format"], "L")

    def test_source_safety_has_no_capture_action_executor_or_input_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/ocr_preprocessing.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "mss",
            "capture_full_screen",
            "capture_monitor",
            "PopupDetector",
            "popup_detector",
            "anti-cheat",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
