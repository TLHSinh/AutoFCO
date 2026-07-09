from pathlib import Path
import inspect
import tempfile
import unittest

from PIL import Image

from fc_auto.domain.errors import TemplateMatcherError
from fc_auto.vision import template_matcher as template_matcher_module
from fc_auto.vision.template_matcher import (
    SearchRegion,
    TemplateImage,
    TemplateMatchResult,
    TemplateMatcher,
)


def _write_grayscale_png(path: Path, pixels: list[list[int]]) -> None:
    height = len(pixels)
    width = len(pixels[0])
    image = Image.new("L", (width, height))
    image.putdata([pixel for row in pixels for pixel in row])
    image.save(path)


def _target_with_pattern(x: int, y: int) -> tuple[tuple[int, ...], ...]:
    target = [[0 for _ in range(6)] for _ in range(6)]
    pattern = ((10, 80), (160, 240))
    for row_index, row in enumerate(pattern):
        for column_index, pixel in enumerate(row):
            target[y + row_index][x + column_index] = pixel
    return tuple(tuple(row) for row in target)


class TemplateMatcherTests(unittest.TestCase):
    def test_load_read_valid_generated_template_image(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_path = Path(tmp_dir) / "template.png"
            _write_grayscale_png(template_path, [[1, 2], [3, 4]])

            template = TemplateMatcher().load_template(template_path)

        self.assertEqual("template.png", template.name)
        self.assertEqual(2, template.width)
        self.assertEqual(2, template.height)
        self.assertEqual(((1, 2), (3, 4)), template.pixels)

    def test_missing_template_file_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(TemplateMatcherError, "does not exist"):
            TemplateMatcher().load_template("missing_template.png")

    def test_empty_template_file_raises_clear_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            template_path = Path(tmp_dir) / "empty.png"
            template_path.write_bytes(b"")

            with self.assertRaisesRegex(TemplateMatcherError, "empty"):
                TemplateMatcher().load_template(template_path)

    def test_invalid_threshold_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(TemplateMatcherError, "threshold"):
            TemplateMatcher(default_threshold=1.1)

        with self.assertRaisesRegex(TemplateMatcherError, "threshold"):
            TemplateMatcher().match(((1,),), ((1,),), threshold=-0.1)

    def test_exact_template_match_succeeds_on_generated_image(self) -> None:
        template = ((10, 80), (160, 240))
        target = _target_with_pattern(x=2, y=1)

        result = TemplateMatcher(default_threshold=1.0).match(target, template)

        self.assertTrue(result.matched)
        self.assertEqual(1.0, result.score)
        self.assertEqual((2, 1), (result.x, result.y))
        self.assertEqual((3, 2), (result.center_x, result.center_y))

    def test_no_match_below_threshold_returns_false(self) -> None:
        result = TemplateMatcher(default_threshold=0.99).match(
            ((0, 0), (0, 0)),
            ((255,),),
        )

        self.assertFalse(result.matched)
        self.assertIsNone(result.x)
        self.assertIsNone(result.center_x)
        self.assertLess(result.score, 0.99)

    def test_region_constrained_match_succeeds_when_region_contains_template(self) -> None:
        template = ((10, 80), (160, 240))
        target = _target_with_pattern(x=3, y=2)

        result = TemplateMatcher(default_threshold=1.0).match(
            target,
            template,
            search_region=SearchRegion(x=2, y=1, width=4, height=4, region_id="test_region"),
        )

        self.assertTrue(result.matched)
        self.assertEqual((3, 2), (result.x, result.y))
        self.assertEqual("test_region", result.search_region.region_id)

    def test_region_constrained_match_fails_when_region_excludes_template(self) -> None:
        template = ((10, 80), (160, 240))
        target = _target_with_pattern(x=3, y=2)

        result = TemplateMatcher(default_threshold=1.0).match(
            target,
            template,
            search_region=(0, 0, 3, 3),
        )

        self.assertFalse(result.matched)
        self.assertNotEqual((3, 2), (result.x, result.y))

    def test_invalid_search_bounds_raise_clear_error(self) -> None:
        with self.assertRaisesRegex(TemplateMatcherError, "Search region"):
            TemplateMatcher().match(
                ((1, 2), (3, 4)),
                ((1,),),
                search_region={"x": 0, "y": 0, "width": 2},
            )

        with self.assertRaisesRegex(TemplateMatcherError, "inside target image bounds"):
            TemplateMatcher().match(
                ((1, 2), (3, 4)),
                ((1,),),
                search_region=(1, 1, 3, 3),
            )

    def test_template_larger_than_target_raises_clear_error(self) -> None:
        with self.assertRaisesRegex(TemplateMatcherError, "larger"):
            TemplateMatcher().match(((1,),), ((1, 2), (3, 4)))

    def test_result_to_dict_is_stable_and_metadata_safe(self) -> None:
        metadata = {"nested": {"value": 1}}
        result = TemplateMatcher(default_threshold=1.0).match(
            ((9,),),
            ((9,),),
            metadata=metadata,
        )
        metadata["nested"]["value"] = 99

        result_dict = result.to_dict()

        self.assertEqual(
            {
                "matched",
                "score",
                "template_name",
                "x",
                "y",
                "width",
                "height",
                "center_x",
                "center_y",
                "threshold",
                "search_region",
                "metadata",
            },
            set(result_dict),
        )
        self.assertEqual(1, result_dict["metadata"]["nested"]["value"])

    def test_visually_identical_semantic_templates_are_allowed(self) -> None:
        pixels = ((20, 40), (60, 80))
        target = (
            (0, 0, 0),
            (0, 20, 40),
            (0, 60, 80),
        )
        matcher = TemplateMatcher(default_threshold=1.0)
        sell_open = TemplateImage("sell_button.png", 2, 2, pixels)
        sell_confirm = TemplateImage("sell_confirm_button.png", 2, 2, pixels)

        open_result = matcher.match(target, sell_open, search_region=(1, 1, 2, 2))
        confirm_result = matcher.match(target, sell_confirm, search_region=(1, 1, 2, 2))

        self.assertTrue(open_result.matched)
        self.assertTrue(confirm_result.matched)
        self.assertEqual("sell_button.png", open_result.template_name)
        self.assertEqual("sell_confirm_button.png", confirm_result.template_name)

    def test_template_match_result_validates_public_contract(self) -> None:
        with self.assertRaisesRegex(TemplateMatcherError, "score"):
            TemplateMatchResult(
                matched=True,
                score=1.5,
                template_name="template.png",
                x=0,
                y=0,
                width=1,
                height=1,
                center_x=0,
                center_y=0,
                threshold=0.9,
            )

    def test_source_safety_has_no_real_automation_or_ocr_dependencies(self) -> None:
        source = inspect.getsource(template_matcher_module)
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
