from __future__ import annotations

import inspect
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from fc_auto.ocr import digit_template_recognizer as recognizer_module
from fc_auto.ocr.digit_template_models import (
    DigitTemplateThresholds,
    REQUIRED_DIGIT_TEMPLATE_LABELS,
    label_to_text,
)
from fc_auto.ocr.digit_template_recognizer import (
    BUY_MAX_PRICE_RE,
    DigitTemplateRecognizer,
    DigitTemplateRecognizerError,
    load_digit_template_library,
    normalize_b_suffix_price,
    normalize_compact_price,
    resolve_safe_output_path,
)


FONT: dict[str, tuple[str, ...]] = {
    "0": ("1111", "1001", "1001", "1001", "1111"),
    "1": ("010", "110", "010", "010", "111"),
    "2": ("111", "001", "111", "100", "111"),
    "3": ("111", "001", "111", "001", "111"),
    "4": ("101", "101", "111", "001", "001"),
    "5": ("111", "100", "111", "001", "111"),
    "6": ("111", "100", "111", "101", "111"),
    "7": ("111", "001", "001", "001", "001"),
    "8": ("111", "101", "111", "101", "111"),
    "9": ("111", "101", "111", "001", "111"),
    "B": ("110", "101", "110", "101", "110"),
    "M": ("10001", "11011", "10101", "10001", "10001"),
    "comma": ("0", "0", "0", "1", "1"),
    "dot": ("0", "0", "0", "1", "0"),
}

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REFRESHED_1920_EXPECTATIONS = {
    "1.42B.png": ("1.42B", 1_420_000_000),
    "2.21B.png": ("2.21B", 2_210_000_000),
    "4.86B.png": ("4.86B", 4_860_000_000),
    "5.04B.png": ("5.04B", 5_040_000_000),
    "17.5B.png": ("17.5B", 17_500_000_000),
    "24.9B.png": ("24.9B", 24_900_000_000),
    "158B.png": ("158B", 158_000_000_000),
    "197M.png": ("197M", 197_000_000),
    "253M.png": ("253M", 253_000_000),
    "283M.png": ("283M", 283_000_000),
    "384M.png": ("384M", 384_000_000),
    "576M.png": ("576M", 576_000_000),
}


def write_binary_png(path: Path, rows: tuple[str, ...], *, scale: int = 3) -> None:
    padded_rows = ("0" * (len(rows[0]) + 2),) + tuple(f"0{row}0" for row in rows) + (
        "0" * (len(rows[0]) + 2),
    )
    height = len(padded_rows) * scale
    width = len(padded_rows[0]) * scale
    image = Image.new("L", (width, height), 251)
    pixels = image.load()
    for y, row in enumerate(padded_rows):
        for x, value in enumerate(row):
            if value == "1":
                for dy in range(scale):
                    for dx in range(scale):
                        pixels[(x * scale) + dx, (y * scale) + dy] = 79
    image.save(path)


def label_rows(label: str) -> tuple[str, ...]:
    return FONT[label]


def text_to_rows(text: str, *, decimal_label: str = "comma") -> tuple[str, ...]:
    labels = [decimal_label if char == "." else "comma" if char == "," else char for char in text]
    height = max(len(label_rows(label)) for label in labels)
    rows: list[str] = []
    for y in range(height):
        parts: list[str] = []
        for label in labels:
            glyph = label_rows(label)
            glyph_width = len(glyph[0])
            parts.append(glyph[y] if y < len(glyph) else "0" * glyph_width)
            parts.append("0")
        rows.append("".join(parts[:-1]))
    return tuple(rows)


def write_template_tree(base_dir: Path, *, ambiguous: bool = False) -> None:
    target_dir = base_dir / "buy.max_price"
    for label in REQUIRED_DIGIT_TEMPLATE_LABELS:
        label_dir = target_dir / label
        label_dir.mkdir(parents=True, exist_ok=True)
        rows = label_rows(label)
        if ambiguous and label == "9":
            rows = label_rows("5")
        write_binary_png(label_dir / f"{label}_001.png", rows)


def write_optional_m_template(base_dir: Path) -> None:
    label_dir = base_dir / "buy.max_price" / "M"
    label_dir.mkdir(parents=True, exist_ok=True)
    write_binary_png(label_dir / "M_001.png", label_rows("M"))


def write_optional_dot_template(base_dir: Path) -> None:
    label_dir = base_dir / "buy.max_price" / "dot"
    label_dir.mkdir(parents=True, exist_ok=True)
    write_binary_png(label_dir / "dot_001.png", label_rows("dot"))


class DigitTemplateRecognizerTests(unittest.TestCase):
    def test_template_directory_loading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            write_template_tree(base)

            library = load_digit_template_library(template_dir=base, target_id="buy.max_price")

        self.assertEqual(library.target_id, "buy.max_price")
        self.assertEqual(set(REQUIRED_DIGIT_TEMPLATE_LABELS), {template.label for template in library.templates})

    def test_missing_label_folder_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            write_template_tree(base)
            for path in (base / "buy.max_price" / "B").glob("*.png"):
                path.unlink()
            (base / "buy.max_price" / "B").rmdir()

            with self.assertRaisesRegex(DigitTemplateRecognizerError, "Missing required label folders"):
                load_digit_template_library(template_dir=base, target_id="buy.max_price")

    def test_comma_and_b_label_mapping(self) -> None:
        self.assertEqual(label_to_text("comma"), ",")
        self.assertEqual(label_to_text("dot"), ".")
        self.assertEqual(label_to_text("B"), "B")
        self.assertEqual(label_to_text("M"), "M")

    def test_valid_buy_max_price_grammar(self) -> None:
        self.assertRegex("1,300B", BUY_MAX_PRICE_RE)
        self.assertRegex("20,800B", BUY_MAX_PRICE_RE)
        self.assertRegex("1,042,000B", BUY_MAX_PRICE_RE)
        self.assertRegex("1.22B", BUY_MAX_PRICE_RE)
        self.assertRegex("30.9B", BUY_MAX_PRICE_RE)
        self.assertRegex("168M", BUY_MAX_PRICE_RE)

    def test_invalid_grammar_rejection(self) -> None:
        self.assertIsNone(BUY_MAX_PRICE_RE.fullmatch("1300B"))
        self.assertIsNone(BUY_MAX_PRICE_RE.fullmatch("20,80B"))
        self.assertIsNone(BUY_MAX_PRICE_RE.fullmatch("1.234B"))
        self.assertIsNone(BUY_MAX_PRICE_RE.fullmatch("1,042,0008"))

    def test_b_suffix_normalization_and_zero_rejection(self) -> None:
        self.assertEqual(normalize_b_suffix_price("1,300B"), 1_300_000_000_000)
        self.assertEqual(normalize_b_suffix_price("20,800B"), 20_800_000_000_000)
        with self.assertRaisesRegex(DigitTemplateRecognizerError, "positive"):
            normalize_b_suffix_price("0B")

    def test_compact_b_and_m_normalization(self) -> None:
        self.assertEqual(normalize_compact_price("1.22B"), 1_220_000_000)
        self.assertEqual(normalize_compact_price("30.9B"), 30_900_000_000)
        self.assertEqual(normalize_compact_price("168M"), 168_000_000)

    def test_optional_m_template_is_loaded_without_becoming_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            write_template_tree(base)
            without_m = load_digit_template_library(template_dir=base, target_id="buy.max_price")
            write_optional_m_template(base)
            with_m = load_digit_template_library(template_dir=base, target_id="buy.max_price")

        self.assertNotIn("M", without_m.labels)
        self.assertIn("M", with_m.labels)

    def test_optional_dot_template_is_loaded_without_becoming_required(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir)
            write_template_tree(base)
            without_dot = load_digit_template_library(template_dir=base, target_id="buy.max_price")
            write_optional_dot_template(base)
            with_dot = load_digit_template_library(template_dir=base, target_id="buy.max_price")

        self.assertNotIn("dot", without_dot.labels)
        self.assertIn("dot", with_dot.labels)

    def test_recognizes_new_decimal_b_and_m_formats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base)
            write_optional_m_template(base)
            decimal_image = Path(tmp_dir) / "1.22B.png"
            million_image = Path(tmp_dir) / "168M.png"
            write_binary_png(decimal_image, text_to_rows("1.22B"))
            write_binary_png(million_image, text_to_rows("168M"))
            recognizer = DigitTemplateRecognizer(
                template_dir=base,
                target_id="buy.max_price",
                thresholds=DigitTemplateThresholds(
                    min_score=0.5,
                    min_margin=0.0,
                    strict_min_score=0.5,
                    strict_min_margin=0.0,
                ),
            )

            decimal_result = recognizer.recognize_image(decimal_image)
            million_result = recognizer.recognize_image(million_image)

        self.assertTrue(decimal_result.valid)
        self.assertEqual(decimal_result.recognized_text, "1.22B")
        self.assertEqual(decimal_result.normalized_base_value, 1_220_000_000)
        self.assertEqual(decimal_result.metadata["raw_recognized_text"], "1,22B")
        self.assertTrue(million_result.valid)
        self.assertEqual(million_result.recognized_text, "168M")
        self.assertEqual(million_result.normalized_base_value, 168_000_000)

    def test_recognizes_decimal_b_with_explicit_dot_template(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base)
            write_optional_dot_template(base)
            decimal_image = Path(tmp_dir) / "3.21B.png"
            write_binary_png(decimal_image, text_to_rows("3.21B", decimal_label="dot"))
            recognizer = DigitTemplateRecognizer(
                template_dir=base,
                target_id="buy.max_price",
                thresholds=DigitTemplateThresholds(
                    min_score=0.5,
                    min_margin=0.0,
                    strict_min_score=0.5,
                    strict_min_margin=0.0,
                ),
            )

            result = recognizer.recognize_image(decimal_image)

        self.assertTrue(result.valid)
        self.assertEqual(result.recognized_text, "3.21B")
        self.assertEqual(result.normalized_base_value, 3_210_000_000)
        loaded_labels = {template["label"] for template in result.metadata["template_library"]["templates"]}
        self.assertIn("dot", loaded_labels)
        self.assertEqual(result.per_character[1].best_label, "dot")

    def test_1920_currency_refresh_templates_recognize_labeled_b_and_m_prices(self) -> None:
        template_dir = (
            PROJECT_ROOT
            / "configs/ocr_digit_templates/fc_online_1920x1080_physical/v1"
        )
        image_dir = (
            PROJECT_ROOT
            / "exports/ocr_digit_validation/fc_online_1920x1080_physical/v1/buy.max_price/images"
        )
        recognizer = DigitTemplateRecognizer(
            template_dir=template_dir,
            target_id="buy.max_price",
            thresholds=DigitTemplateThresholds(
                min_score=0.65,
                min_margin=0.0,
                strict_min_score=0.65,
                strict_min_margin=0.0,
            ),
        )

        self.assertIn("M", recognizer.library.labels)
        self.assertIn("dot", recognizer.library.labels)
        for filename, (expected_text, expected_value) in REFRESHED_1920_EXPECTATIONS.items():
            with self.subTest(filename=filename):
                result = recognizer.recognize_image(image_dir / filename)
                self.assertTrue(result.valid, result.to_dict())
                self.assertEqual(result.recognized_text, expected_text)
                self.assertEqual(result.normalized_base_value, expected_value)
                self.assertGreaterEqual(result.confidence, 0.65)

    def test_segmentation_left_to_right_and_json_serialization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base)
            image = Path(tmp_dir) / "20800B.png"
            write_binary_png(image, text_to_rows("20,800B"))

            result = DigitTemplateRecognizer(template_dir=base, target_id="buy.max_price").recognize_image(image)

        self.assertTrue(result.valid)
        self.assertEqual(result.recognized_text, "20,800B")
        self.assertEqual(result.normalized_base_value, 20_800_000_000_000)
        self.assertEqual(result.per_character[0].best_label, "2")
        self.assertIn("per_character", result.to_dict())

    def test_low_score_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base)
            image = Path(tmp_dir) / "bad.png"
            rows = list(text_to_rows("2B"))
            rows[0] = rows[0].replace("111", "101", 1)
            write_binary_png(image, tuple(rows))

            result = DigitTemplateRecognizer(
                template_dir=base,
                target_id="buy.max_price",
                thresholds=DigitTemplateThresholds(min_score=0.99),
            ).recognize_image(image)

        self.assertFalse(result.valid)
        self.assertEqual(result.failure_reason, "low_score")

    def test_low_margin_and_ambiguous_digit_rejection_without_autocorrection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base, ambiguous=True)
            image = Path(tmp_dir) / "ambiguous.png"
            write_binary_png(image, text_to_rows("9B"))

            result = DigitTemplateRecognizer(template_dir=base, target_id="buy.max_price").recognize_image(image)

        self.assertFalse(result.valid)
        self.assertEqual(result.failure_reason, "ambiguous")
        self.assertNotIn("corrected", str(result.to_dict()).lower())

    def test_ambiguous_0_vs_6_rejection(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base)
            zero_template = next((base / "buy.max_price" / "0").glob("*.png"))
            write_binary_png(zero_template, label_rows("6"))
            image = Path(tmp_dir) / "ambiguous_0.png"
            write_binary_png(image, text_to_rows("6B"))

            result = DigitTemplateRecognizer(template_dir=base, target_id="buy.max_price").recognize_image(image)

        self.assertFalse(result.valid)
        self.assertEqual(result.failure_reason, "ambiguous")

    def test_debug_path_safety(self) -> None:
        with self.assertRaisesRegex(DigitTemplateRecognizerError, "protected"):
            resolve_safe_output_path(Path("assets/debug"))

    def test_debug_output_writes_project_local_diagnostics(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            base = Path(tmp_dir) / "templates"
            write_template_tree(base)
            image = Path(tmp_dir) / "1300B.png"
            write_binary_png(image, text_to_rows("1,300B"))
            with tempfile.TemporaryDirectory(dir=Path.cwd() / "exports") as debug_parent:
                debug_dir = Path(debug_parent) / "digit_debug"

                result = DigitTemplateRecognizer(template_dir=base, target_id="buy.max_price").recognize_image(
                    image,
                    save_debug=debug_dir,
                )

                self.assertTrue(result.valid)
                self.assertTrue((debug_dir / "thresholded_input.png").exists())
                self.assertTrue((debug_dir / "segmentation_overlay.png").exists())
                self.assertTrue((debug_dir / "diagnostics.json").exists())

    def test_source_safety_has_no_live_workflow_click_or_submit_behavior(self) -> None:
        source = inspect.getsource(recognizer_module)
        forbidden = (
            "pyautogui",
            "pynput",
            "pytesseract",
            "paddleocr",
            "ActionExecutor",
            "confirm_button",
            "max_price_click",
            "click(",
            "submit",
            "SetForegroundWindow",
            "ReadProcessMemory",
            "WriteProcessMemory",
            "CreateRemoteThread",
            "packet",
            "anti-cheat",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
