from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_script():
    script_path = PROJECT_ROOT / "scripts" / "check_supplied_image_ocr.py"
    spec = importlib.util.spec_from_file_location("check_supplied_image_ocr", script_path)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not import check_supplied_image_ocr.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def write_large_bmp(path: Path, width: int = 1917, height: int = 1117) -> None:
    row_stride = ((width * 24 + 31) // 32) * 4
    pixel_size = row_stride * height
    header = (
        b"BM"
        + (54 + pixel_size).to_bytes(4, "little")
        + b"\x00\x00\x00\x00"
        + (54).to_bytes(4, "little")
        + (40).to_bytes(4, "little")
        + width.to_bytes(4, "little", signed=True)
        + height.to_bytes(4, "little", signed=True)
        + (1).to_bytes(2, "little")
        + (24).to_bytes(2, "little")
        + (0).to_bytes(4, "little")
        + pixel_size.to_bytes(4, "little")
        + b"\x00" * 16
    )
    path.write_bytes(header + (b"\x00" * pixel_size))


class CheckSuppliedImageOcrScriptTests(unittest.TestCase):
    def test_list_targets_outputs_supported_contracts(self) -> None:
        script = load_script()
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--list-targets"])

        self.assertEqual(exit_code, 0)
        self.assertIn("buy.max_price", output.getvalue())
        self.assertIn("sell.order_table_first_row", output.getvalue())

    def test_default_no_image_mode_exits_safely(self) -> None:
        script = load_script()
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("No supplied image path", text)
        self.assertIn("Requested engine: none", text)

    def test_fake_backend_mode_works_with_generated_image(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--target",
                        "buy.max_price",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Requested engine: fake", text)
        self.assertIn("buy.max_price: OK", text)
        self.assertIn("parsed=140000000000000", text)

    def test_preprocess_option_works_with_fake_backend(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--target",
                        "buy.max_price",
                        "--preprocess",
                        "grayscale",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Preprocessing modes: grayscale", text)
        self.assertIn("preprocess=grayscale", text)

    def test_compare_preprocessing_works_with_fake_backend(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--target",
                        "buy.max_price",
                        "--compare-preprocessing",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("preprocessing comparison", text)
        self.assertIn("preprocess=none", text)
        self.assertIn("preprocess=grayscale_threshold", text)

    def test_report_works_with_fake_backend_for_buy_workflow(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--report",
                        "--workflow",
                        "buy",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("report: READY workflow=buy backend=fake targets=3", text)
        self.assertIn("buy.max_price: best=none", text)
        self.assertIn("buy.order_table_last_row", text)
        self.assertNotIn("sell.min_price", text)

    def test_report_works_with_fake_backend_for_sell_workflow(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--report",
                        "--workflow",
                        "sell",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("report: READY workflow=sell backend=fake targets=3", text)
        self.assertIn("sell.min_price: best=none", text)
        self.assertIn("sell.order_table_first_row", text)

    def test_report_works_with_fake_backend_for_all_workflows_and_preprocess_all(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--report",
                        "--workflow",
                        "all",
                        "--preprocess",
                        "all",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("report: READY workflow=all backend=fake targets=6", text)
        self.assertIn("buy.max_price: best=none", text)
        self.assertIn("sell.min_price: best=none", text)
        self.assertIn("candidates:", text)
        self.assertIn("grayscale_threshold", text)

    def test_report_with_unavailable_real_backend_is_safe(self) -> None:
        script = load_script()
        script.OcrBackendFactory = lambda: OcrBackendFactory(module_checker=lambda name: False)
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "paddle",
                        "--image",
                        str(image_path),
                        "--report",
                        "--workflow",
                        "buy",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Requested engine: paddle", text)
        self.assertIn("report: REVIEW workflow=buy backend=paddle targets=3", text)

    def test_compare_ground_truth_works_with_fake_backend_and_temp_json(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir)
            image_path = temp_path / "generated.bmp"
            truth_path = temp_path / "truth.json"
            write_large_bmp(image_path)
            truth_path.write_text(
                json.dumps(
                    {
                        "workflow": "buy",
                        "expectations": {
                            "buy.max_price": {"parsed_price": 140_000_000_000_000},
                            "buy.price_input": {"raw_text": "150,000B"},
                            "buy.order_table_last_row": {"raw_text_contains": ["150,000B", "1"]},
                        },
                    }
                ),
                encoding="utf-8",
            )
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--workflow",
                        "buy",
                        "--compare-ground-truth",
                        "--ground-truth",
                        str(truth_path),
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("ground truth: MATCH workflow=buy targets=3", text)
        self.assertIn("buy.max_price: status=parsed_price_match", text)
        self.assertIn("buy.order_table_last_row: status=match", text)

    def test_compare_ground_truth_supports_inline_expected_target(self) -> None:
        script = load_script()
        with tempfile.TemporaryDirectory() as temp_dir:
            image_path = Path(temp_dir) / "generated.bmp"
            write_large_bmp(image_path)
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--engine",
                        "fake",
                        "--image",
                        str(image_path),
                        "--target",
                        "buy.max_price",
                        "--compare-ground-truth",
                        "--expected-target",
                        "buy.max_price=140000000000000",
                    ]
                )

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("ground truth: MATCH workflow=all targets=1", text)
        self.assertIn("status=parsed_price_match", text)

    def test_missing_explicit_ground_truth_path_fails_clearly(self) -> None:
        script = load_script()
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--ground-truth", "missing_truth.json"])

        self.assertEqual(exit_code, 1)
        self.assertIn("Ground-truth error", output.getvalue())
        self.assertIn("does not exist", output.getvalue())

    def test_source_safety_has_no_real_automation_dependencies(self) -> None:
        source = Path("scripts/check_supplied_image_ocr.py").read_text(encoding="utf-8")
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
