from __future__ import annotations

import csv
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from fc_auto.ocr.digit_template_recognizer import (
    DigitTemplateRecognizer,
    DigitTemplateRecognizerError,
    load_benchmark_labels,
    run_digit_template_benchmark,
    run_digit_template_threshold_sweep,
)


ROOT = Path(__file__).resolve().parents[2]
BENCHMARK_SCRIPT_PATH = ROOT / "scripts" / "benchmark_digit_templates.py"
SINGLE_SCRIPT_PATH = ROOT / "scripts" / "recognize_digit_template_image.py"
REQUIRED_LABELS = ("0", "1", "2", "3", "4", "5", "6", "7", "8", "9", "comma", "B")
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
    "comma": ("0", "0", "0", "1", "1"),
}


def load_script(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_binary_png(path: Path, rows: tuple[str, ...], *, scale: int = 3) -> None:
    padded_rows = ("0" * (len(rows[0]) + 2),) + tuple(f"0{row}0" for row in rows) + (
        "0" * (len(rows[0]) + 2),
    )
    image = Image.new("L", (len(padded_rows[0]) * scale, len(padded_rows) * scale), 251)
    pixels = image.load()
    for y, row in enumerate(padded_rows):
        for x, value in enumerate(row):
            if value == "1":
                for dy in range(scale):
                    for dx in range(scale):
                        pixels[(x * scale) + dx, (y * scale) + dy] = 79
    image.save(path)


def text_to_rows(text: str) -> tuple[str, ...]:
    labels = ["comma" if char == "," else char for char in text]
    rows: list[str] = []
    for y in range(5):
        parts: list[str] = []
        for label in labels:
            parts.append(FONT[label][y])
            parts.append("0")
        rows.append("".join(parts[:-1]))
    return tuple(rows)


def write_template_tree(base_dir: Path) -> None:
    for label in REQUIRED_LABELS:
        label_dir = base_dir / "buy.max_price" / label
        label_dir.mkdir(parents=True, exist_ok=True)
        write_binary_png(label_dir / f"{label}_001.png", FONT[label])


def write_labels(path: Path, rows: list[tuple[str, str, int]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(["file", "target_id", "expected_text", "expected_base_value"])
        for file_name, expected_text, expected_base_value in rows:
            writer.writerow([file_name, "buy.max_price", expected_text, expected_base_value])


class DigitTemplateBenchmarkTests(unittest.TestCase):
    def make_validation_tree(self, root: Path) -> tuple[Path, Path, Path]:
        template_dir = root / "templates"
        validation_dir = root / "validation"
        image_dir = validation_dir / "images"
        image_dir.mkdir(parents=True)
        write_template_tree(template_dir)
        return template_dir, validation_dir, image_dir

    def test_benchmark_label_loading(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            labels_csv = Path(tmp_dir) / "labels.csv"
            write_labels(labels_csv, [("1300B.png", "1,300B", 1_300_000_000_000)])

            labels = load_benchmark_labels(labels_csv, target_id="buy.max_price")

        self.assertEqual(labels[0].file, "1300B.png")
        self.assertEqual(labels[0].expected_base_value, 1_300_000_000_000)

    def test_benchmark_exact_accuracy_and_json_serialization(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "1300B.png", text_to_rows("1,300B"))
            write_binary_png(image_dir / "20800B.png", text_to_rows("20,800B"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(
                labels_csv,
                [
                    ("1300B.png", "1,300B", 1_300_000_000_000),
                    ("20800B.png", "20,800B", 20_800_000_000_000),
                ],
            )
            recognizer = DigitTemplateRecognizer(template_dir=template_dir, target_id="buy.max_price")

            report = run_digit_template_benchmark(
                recognizer=recognizer,
                validation_dir=validation_dir,
                labels_csv=labels_csv,
            )

        self.assertEqual(report.total_images, 2)
        self.assertEqual(report.exact_text_accuracy, 1.0)
        self.assertEqual(report.exact_base_value_accuracy, 1.0)
        self.assertEqual(report.false_accept_count, 0)
        self.assertIn("per_label_confusion", report.to_dict())

    def test_benchmark_can_reuse_buy_labels_for_sell_logical_target(self) -> None:
        script = load_script(BENCHMARK_SCRIPT_PATH, "benchmark_digit_templates_sell_alias")
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "1300B.png", text_to_rows("1,300B"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("1300B.png", "1,300B", 1_300_000_000_000)])
            with tempfile.TemporaryDirectory(dir=Path.cwd() / "exports") as output_parent:
                output_json = Path(output_parent) / "sell_benchmark.json"
                lines: list[str] = []

                code = script.main(
                    [
                        "--template-dir", str(template_dir),
                        "--validation-dir", str(validation_dir),
                        "--target-id", "sell.min_price",
                        "--template-target-id", "buy.max_price",
                        "--labels-target-id", "buy.max_price",
                        "--labels-csv", str(labels_csv),
                        "--output-json", str(output_json),
                    ],
                    output=lines.append,
                )

                self.assertEqual(code, 0)
                data = json.loads(output_json.read_text(encoding="utf-8"))
                self.assertEqual(data["target_id"], "sell.min_price")
                self.assertEqual(data["template_target_id"], "buy.max_price")
                self.assertEqual(data["labels_target_id"], "buy.max_price")
                self.assertTrue(data["shared_template_library"])
                self.assertEqual(data["exact_base_value_accuracy"], 1.0)

    def test_single_image_cli_can_report_sell_with_buy_template_library(self) -> None:
        script = load_script(SINGLE_SCRIPT_PATH, "recognize_digit_template_image_sell_alias")
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir = root / "templates"
            write_template_tree(template_dir)
            image = root / "1300B.png"
            write_binary_png(image, text_to_rows("1,300B"))
            with tempfile.TemporaryDirectory(dir=Path.cwd() / "exports") as output_parent:
                output_json = Path(output_parent) / "sell_single.json"

                code = script.main(
                    [
                        "--template-dir", str(template_dir),
                        "--target-id", "sell.min_price",
                        "--template-target-id", "buy.max_price",
                        "--image", str(image),
                        "--output-json", str(output_json),
                    ],
                    output=lambda _: None,
                )

                self.assertEqual(code, 0)
                data = json.loads(output_json.read_text(encoding="utf-8"))
                self.assertEqual(data["target_id"], "sell.min_price")
                self.assertEqual(data["template_target_id"], "buy.max_price")
                self.assertTrue(data["shared_template_library"])

    def test_benchmark_false_accept_counting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "1300B.png", text_to_rows("1,300B"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("1300B.png", "1,400B", 1_400_000_000_000)])
            recognizer = DigitTemplateRecognizer(template_dir=template_dir, target_id="buy.max_price")

            report = run_digit_template_benchmark(
                recognizer=recognizer,
                validation_dir=validation_dir,
                labels_csv=labels_csv,
            )

        self.assertEqual(report.false_accept_count, 1)
        self.assertEqual(report.failure_examples[0]["false_accept"], True)

    def test_benchmark_no_read_counting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            Image_path = image_dir / "blank.png"
            write_binary_png(Image_path, ("000", "000", "000"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("blank.png", "1,300B", 1_300_000_000_000)])
            recognizer = DigitTemplateRecognizer(template_dir=template_dir, target_id="buy.max_price")

            report = run_digit_template_benchmark(
                recognizer=recognizer,
                validation_dir=validation_dir,
                labels_csv=labels_csv,
            )

        self.assertEqual(report.no_read_count, 1)
        self.assertEqual(report.false_accept_count, 0)

    def test_threshold_sweep_reports_per_threshold_counts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "1300B.png", text_to_rows("1,300B"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("1300B.png", "1,300B", 1_300_000_000_000)])

            summaries = run_digit_template_threshold_sweep(
                template_dir=template_dir,
                target_id="buy.max_price",
                validation_dir=validation_dir,
                labels_csv=labels_csv,
                thresholds=(0.5, 0.9),
            )

        self.assertEqual([summary.threshold for summary in summaries], [0.5, 0.9])
        self.assertEqual(summaries[0].accepted_count, 1)
        self.assertEqual(summaries[0].accepted_correct_base_value_count, 1)
        self.assertEqual(summaries[0].false_accept_count, 0)
        self.assertIn("worst_accepted_confidence", summaries[0].to_dict())

    def test_debug_failure_path_safety(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "blank.png", ("000", "000", "000"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("blank.png", "1,300B", 1_300_000_000_000)])
            recognizer = DigitTemplateRecognizer(template_dir=template_dir, target_id="buy.max_price")

            with self.assertRaisesRegex(DigitTemplateRecognizerError, "protected"):
                run_digit_template_benchmark(
                    recognizer=recognizer,
                    validation_dir=validation_dir,
                    labels_csv=labels_csv,
                    save_debug_failures=Path("configs/debug"),
                )

    def test_single_image_cli_writes_json(self) -> None:
        script = load_script(SINGLE_SCRIPT_PATH, "recognize_digit_template_image")
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir = root / "templates"
            write_template_tree(template_dir)
            image = root / "1300B.png"
            write_binary_png(image, text_to_rows("1,300B"))
            with tempfile.TemporaryDirectory(dir=Path.cwd() / "exports") as output_parent:
                output_json = Path(output_parent) / "single.json"
                lines: list[str] = []

                code = script.main(
                    [
                        "--template-dir",
                        str(template_dir),
                        "--target-id",
                        "buy.max_price",
                        "--image",
                        str(image),
                        "--output-json",
                        str(output_json),
                    ],
                    output=lines.append,
                )

                self.assertEqual(code, 0)
                self.assertTrue(output_json.exists())
                data = json.loads(output_json.read_text(encoding="utf-8"))
                self.assertEqual(data["recognized_text"], "1,300B")

    def test_benchmark_cli_writes_json_and_reports_false_accept(self) -> None:
        script = load_script(BENCHMARK_SCRIPT_PATH, "benchmark_digit_templates")
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "1300B.png", text_to_rows("1,300B"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("1300B.png", "1,400B", 1_400_000_000_000)])
            with tempfile.TemporaryDirectory(dir=Path.cwd() / "exports") as output_parent:
                output_json = Path(output_parent) / "benchmark.json"
                lines: list[str] = []

                code = script.main(
                    [
                        "--template-dir",
                        str(template_dir),
                        "--validation-dir",
                        str(validation_dir),
                        "--target-id",
                        "buy.max_price",
                        "--labels-csv",
                        str(labels_csv),
                        "--output-json",
                        str(output_json),
                    ],
                    output=lines.append,
                )

                self.assertEqual(code, 1)
                self.assertIn("false_accept_count=1", "\n".join(lines))
                data = json.loads(output_json.read_text(encoding="utf-8"))
                self.assertEqual(data["false_accept_count"], 1)

    def test_benchmark_cli_supports_min_confidence_and_sweep_json(self) -> None:
        script = load_script(BENCHMARK_SCRIPT_PATH, "benchmark_digit_templates")
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            template_dir, validation_dir, image_dir = self.make_validation_tree(root)
            write_binary_png(image_dir / "1300B.png", text_to_rows("1,300B"))
            labels_csv = validation_dir / "labels.csv"
            write_labels(labels_csv, [("1300B.png", "1,300B", 1_300_000_000_000)])
            with tempfile.TemporaryDirectory(dir=Path.cwd() / "exports") as output_parent:
                output_json = Path(output_parent) / "benchmark_sweep.json"
                lines: list[str] = []

                code = script.main(
                    [
                        "--template-dir",
                        str(template_dir),
                        "--validation-dir",
                        str(validation_dir),
                        "--target-id",
                        "buy.max_price",
                        "--labels-csv",
                        str(labels_csv),
                        "--min-confidence",
                        "0.50",
                        "--confidence-threshold-sweep",
                        "0.50,0.80",
                        "--output-json",
                        str(output_json),
                    ],
                    output=lines.append,
                )

                self.assertEqual(code, 0)
                data = json.loads(output_json.read_text(encoding="utf-8"))
                self.assertEqual(data["min_confidence"], 0.5)
                self.assertEqual(len(data["confidence_threshold_sweep"]), 2)
                self.assertIn("Confidence Threshold Sweep", "\n".join(lines))


if __name__ == "__main__":
    unittest.main()
