from __future__ import annotations

from contextlib import redirect_stdout
from io import StringIO
import importlib.util
from pathlib import Path
import tempfile
import unittest

from fc_auto.ocr.capture_to_ocr import CaptureToOcrReadResult, CaptureToOcrReport


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_script():
    script_path = PROJECT_ROOT / "scripts" / "check_capture_to_ocr.py"
    spec = importlib.util.spec_from_file_location("check_capture_to_ocr", script_path)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not import check_capture_to_ocr.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def make_result(target_id: str = "buy.max_price", region_id: str = "B02") -> CaptureToOcrReadResult:
    return CaptureToOcrReadResult(
        target_id=target_id,
        region_id=region_id,
        raw_text="140,000B",
        normalized_text="140,000B",
        parsed_price=140_000_000_000_000,
        confidence=0.99,
        success=True,
        message="fake live capture result",
        region_bounds={"x": 1, "y": 1, "width": 5, "height": 5},
        contract={"key": target_id, "region_id": region_id},
        metadata={"capture_to_ocr_dry_run": True},
    )


class FakeCaptureToOcrService:
    instances: list["FakeCaptureToOcrService"] = []

    def __init__(self, **kwargs) -> None:  # type: ignore[no-untyped-def]
        self.kwargs = kwargs
        self.calls: list[dict[str, object]] = []
        FakeCaptureToOcrService.instances.append(self)

    def capture_targets(self, targets, **kwargs):  # type: ignore[no-untyped-def]
        self.calls.append({"targets": tuple(targets), **kwargs})
        results = tuple(make_result(target_id=target, region_id="B02") for target in targets)
        return CaptureToOcrReport(
            workflow=str(kwargs.get("workflow", "all")),
            success=True,
            results=results,
            metadata={
                "preprocessing_mode": kwargs.get("preprocessing_mode", "none"),
                "live_capture_requested": True,
            },
        )


class ExplodingCaptureToOcrService:
    def __init__(self, **kwargs) -> None:  # type: ignore[no-untyped-def]
        raise AssertionError("capture service should not be constructed without --live-capture")


class CheckCaptureToOcrScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeCaptureToOcrService.instances = []

    def test_default_script_mode_does_not_call_capture(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = ExplodingCaptureToOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("No live capture was requested", text)
        self.assertIn("Use --live-capture", text)
        self.assertIn("buy.max_price", text)

    def test_dry_run_info_does_not_call_capture(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = ExplodingCaptureToOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--dry-run-info"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Supported capture-to-OCR targets", output.getvalue())

    def test_live_capture_mode_calls_injected_fake_capture_backend(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = FakeCaptureToOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--live-capture", "--engine", "fake", "--target", "buy.max_price"])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Live capture requested: yes", text)
        self.assertIn("buy.max_price: OK", text)
        self.assertEqual(len(FakeCaptureToOcrService.instances), 1)
        self.assertEqual(FakeCaptureToOcrService.instances[0].calls[0]["targets"], ("buy.max_price",))

    def test_workflow_buy_uses_buy_targets(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = FakeCaptureToOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--live-capture", "--engine", "fake", "--workflow", "buy"])

        self.assertEqual(exit_code, 0)
        self.assertEqual(
            FakeCaptureToOcrService.instances[0].calls[0]["targets"],
            ("buy.max_price", "buy.price_input", "buy.order_table_last_row"),
        )

    def test_preprocess_all_runs_every_mode(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = FakeCaptureToOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--live-capture", "--engine", "fake", "--target", "buy.max_price", "--preprocess", "all"])

        self.assertEqual(exit_code, 0)
        self.assertGreater(len(FakeCaptureToOcrService.instances[0].calls), 1)
        modes = {call["preprocessing_mode"] for call in FakeCaptureToOcrService.instances[0].calls}
        self.assertIn("none", modes)
        self.assertIn("grayscale_threshold", modes)

    def test_output_json_is_written_only_when_requested(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = FakeCaptureToOcrService
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "report.json"
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--live-capture",
                        "--engine",
                        "fake",
                        "--target",
                        "buy.max_price",
                        "--output-json",
                        str(output_path),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_path.exists())
            self.assertIn("Wrote capture-to-OCR report JSON", output.getvalue())

    def test_dynamic_region_mode_passes_resolved_regions_to_capture_service(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = FakeCaptureToOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(
                [
                    "--live-capture",
                    "--engine",
                    "fake",
                    "--target",
                    "buy.max_price",
                    "--dynamic-regions",
                    "--anchor-mode",
                    "manual",
                    "--live-parent",
                    "B01:200,150,1360,742",
                ]
            )

        self.assertEqual(exit_code, 0)
        self.assertIn("Dynamic region resolution", output.getvalue())
        call = FakeCaptureToOcrService.instances[0].calls[0]
        resolved_regions = call["resolved_regions"]
        self.assertIn("B02", resolved_regions)
        self.assertEqual(resolved_regions["B02"].metadata["dynamic_region"], True)

    def test_dynamic_region_overlay_is_written_only_when_requested(self) -> None:
        script = load_script()
        script.CaptureToOcrDryRunService = FakeCaptureToOcrService
        with tempfile.TemporaryDirectory() as temp_dir:
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--live-capture",
                        "--engine",
                        "fake",
                        "--target",
                        "buy.max_price",
                        "--dynamic-regions",
                        "--anchor-mode",
                        "manual",
                        "--live-parent",
                        "B01:200,150,1360,742",
                        "--save-overlay",
                        "--overlay-output-dir",
                        temp_dir,
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertIn("Wrote dynamic region overlay", output.getvalue())
            self.assertEqual(len(list(Path(temp_dir).glob("*.svg"))), 1)

    def test_source_safety_has_no_real_automation_dependencies(self) -> None:
        source = Path("scripts/check_capture_to_ocr.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "PopupDetector",
            "popup_detector",
            "anti-cheat",
            "process injection",
            "packet",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
