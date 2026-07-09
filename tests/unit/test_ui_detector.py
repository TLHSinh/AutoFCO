from pathlib import Path
import inspect
import tempfile
import unittest

from PIL import Image

from fc_auto.domain.errors import UIDetectorError
from fc_auto.safety.region_guard import SafeRegion
from fc_auto.vision import ui_detector as ui_detector_module
from fc_auto.vision.template_matcher import TemplateMatcher
from fc_auto.vision.ui_detector import UIDetectionResult, UIDetector
from fc_auto.vision.ui_detector_scope import UiDetectionTarget, default_ui_detection_targets


def _write_grayscale_png(path: Path, pixels: list[list[int]]) -> None:
    height = len(pixels)
    width = len(pixels[0])
    image = Image.new("L", (width, height))
    image.putdata([pixel for row in pixels for pixel in row])
    image.save(path)


def _blank_target(width: int, height: int, value: int = 0) -> tuple[tuple[int, ...], ...]:
    return tuple(tuple(value for _ in range(width)) for _ in range(height))


def _paste(
    target: tuple[tuple[int, ...], ...],
    pixels: tuple[tuple[int, ...], ...],
    *,
    x: int,
    y: int,
) -> tuple[tuple[int, ...], ...]:
    mutable = [list(row) for row in target]
    for row_index, row in enumerate(pixels):
        for column_index, pixel in enumerate(row):
            mutable[y + row_index][x + column_index] = pixel
    return tuple(tuple(row) for row in mutable)


def _single_target_detector(tmp_dir: str, *, target: UiDetectionTarget | None = None) -> UIDetector:
    detection_target = target or UiDetectionTarget(
        target_id="generated_button",
        target_type="control",
        template_filenames=("generated_button.png",),
        search_region_ids=("R01",),
        description="Generated unit-test button.",
    )
    return UIDetector(
        matcher=TemplateMatcher(template_base_dir=tmp_dir, default_threshold=1.0),
        targets=(detection_target,),
    )


class UIDetectorTests(unittest.TestCase):
    def test_detect_generated_target_with_region_constraint(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "generated_button.png", [[10, 80], [160, 240]])
            target = _paste(_blank_target(6, 6), ((10, 80), (160, 240)), x=3, y=2)
            regions = {"R01": SafeRegion("R01", x=3, y=2, width=2, height=2)}

            result = _single_target_detector(tmp_dir).detect("generated_button", target, regions)

        self.assertTrue(result.matched)
        self.assertEqual("generated_button", result.target_id)
        self.assertEqual("generated_button.png", result.template_name)
        self.assertEqual("R01", result.region_id)
        self.assertEqual((3, 2), (result.x, result.y))

    def test_detect_single_target_success_with_default_scope(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "buy_button.png", [[255]])
            detector = UIDetector(matcher=TemplateMatcher(template_base_dir=tmp_dir, default_threshold=1.0))

            result = detector.detect(
                "buy_open_button",
                ((255,),),
                {"R04": SafeRegion("R04", x=0, y=0, width=1, height=1)},
            )

        self.assertTrue(result.matched)
        self.assertEqual("buy_open_button", result.target_id)
        self.assertEqual("R04", result.region_id)

    def test_detect_single_target_no_match_returns_result(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "generated_button.png", [[255]])
            result = _single_target_detector(tmp_dir).detect(
                "generated_button",
                ((0, 0), (0, 0)),
                {"R01": SafeRegion("R01", x=0, y=0, width=2, height=2)},
            )

        self.assertFalse(result.matched)
        self.assertEqual("not_matched", result.reason)
        self.assertIsNone(result.x)

    def test_detect_all_supported_targets_returns_results(self) -> None:
        template_names = {
            filename
            for target in default_ui_detection_targets()
            for filename in target.template_filenames
        }
        region_ids = {
            region_id
            for target in default_ui_detection_targets()
            for region_id in target.all_region_ids()
        }
        with tempfile.TemporaryDirectory() as tmp_dir:
            for filename in template_names:
                _write_grayscale_png(Path(tmp_dir) / filename, [[255]])
            regions = {
                region_id: SafeRegion(region_id, x=0, y=0, width=1, height=1)
                for region_id in region_ids
            }
            detector = UIDetector(matcher=TemplateMatcher(template_base_dir=tmp_dir, default_threshold=1.0))

            results = detector.detect_all(((255,),), regions)

        self.assertEqual(len(default_ui_detection_targets()), len(results))
        self.assertTrue(all(result.matched for result in results))

    def test_unknown_target_id_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(UIDetectorError, "Unknown UI detection target"):
            UIDetector().detect("not_real", ((1,),), {})

    def test_missing_template_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            with self.assertRaisesRegex(UIDetectorError, "could not be loaded"):
                _single_target_detector(tmp_dir).detect(
                    "generated_button",
                    ((1,),),
                    {"R01": SafeRegion("R01", x=0, y=0, width=1, height=1)},
                )

    def test_missing_region_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "generated_button.png", [[255]])
            with self.assertRaisesRegex(UIDetectorError, "not configured"):
                _single_target_detector(tmp_dir).detect("generated_button", ((255,),), {})

    def test_primary_region_too_small_uses_fallback_parent_region(self) -> None:
        target_scope = UiDetectionTarget(
            target_id="confirm_button",
            target_type="control",
            template_filenames=("confirm_button.png",),
            search_region_ids=("B05",),
            fallback_region_ids=("B01",),
            description="Confirm button with parent fallback.",
        )
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "confirm_button.png", [[20, 30], [40, 50]])
            target = _paste(_blank_target(3, 3), ((20, 30), (40, 50)), x=0, y=0)
            result = _single_target_detector(tmp_dir, target=target_scope).detect(
                "confirm_button",
                target,
                {
                    "B05": SafeRegion("B05", x=0, y=0, width=1, height=1),
                    "B01": SafeRegion("B01", x=0, y=0, width=3, height=3),
                },
            )

        self.assertTrue(result.matched)
        self.assertEqual("B01", result.region_id)
        self.assertTrue(result.metadata["used_fallback_region"])

    def test_primary_region_too_small_without_fallback_fails_closed(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "generated_button.png", [[1, 2], [3, 4]])

            with self.assertRaisesRegex(UIDetectorError, "no usable fallback"):
                _single_target_detector(tmp_dir).detect(
                    "generated_button",
                    _blank_target(3, 3),
                    {"R01": SafeRegion("R01", x=0, y=0, width=1, height=1)},
                )

    def test_result_to_dict_is_stable_and_metadata_safe(self) -> None:
        metadata = {"nested": {"value": 1}}
        result = UIDetectionResult(
            target_id="buy_open_button",
            template_name="buy_button.png",
            region_id="R04",
            matched=True,
            score=1.0,
            threshold=0.95,
            metadata=metadata,
        )
        metadata["nested"]["value"] = 99

        result_dict = result.to_dict()

        self.assertEqual(
            {
                "target_id",
                "template_name",
                "region_id",
                "matched",
                "score",
                "threshold",
                "x",
                "y",
                "width",
                "height",
                "center_x",
                "center_y",
                "search_region",
                "reason",
                "message",
                "metadata",
            },
            set(result_dict),
        )
        self.assertEqual(1, result_dict["metadata"]["nested"]["value"])

    def test_popup_targets_are_out_of_scope(self) -> None:
        with self.assertRaisesRegex(UIDetectorError, "future/out of scope"):
            UIDetector().detect("success_popup", ((1,),), {})

    def test_identical_semantic_templates_are_disambiguated_by_target_and_region(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            _write_grayscale_png(Path(tmp_dir) / "sell_button.png", [[70]])
            _write_grayscale_png(Path(tmp_dir) / "sell_confirm_button.png", [[70]])
            target = _blank_target(3, 1)
            target = _paste(target, ((70,),), x=0, y=0)
            target = _paste(target, ((70,),), x=2, y=0)
            detector = UIDetector(matcher=TemplateMatcher(template_base_dir=tmp_dir, default_threshold=1.0))
            regions = {
                "R05": SafeRegion("R05", x=0, y=0, width=1, height=1),
                "S05": SafeRegion("S05", x=2, y=0, width=1, height=1),
            }

            open_result = detector.detect("sell_open_button", target, regions)
            confirm_result = detector.detect("sell_confirm_button", target, regions)

        self.assertTrue(open_result.matched)
        self.assertTrue(confirm_result.matched)
        self.assertEqual("R05", open_result.region_id)
        self.assertEqual("S05", confirm_result.region_id)

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(ui_detector_module)
        forbidden_references = [
            "pyautogui",
            "pynput",
            "paddleocr",
            "pytesseract",
            "mss",
            "ActionExecutor",
            "popup_detector",
            "ReadProcessMemory",
            "CreateRemoteThread",
            "socket",
            "subprocess",
            "ctypes",
        ]
        for forbidden in forbidden_references:
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)


if __name__ == "__main__":
    unittest.main()
