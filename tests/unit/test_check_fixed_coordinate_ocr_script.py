from __future__ import annotations

from contextlib import redirect_stdout
from dataclasses import dataclass
from io import StringIO
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def load_script():
    script_path = PROJECT_ROOT / "scripts" / "check_fixed_coordinate_ocr.py"
    spec = importlib.util.spec_from_file_location("check_fixed_coordinate_ocr", script_path)
    if spec is None or spec.loader is None:
        raise AssertionError("Could not import check_fixed_coordinate_ocr.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@dataclass
class FakeResolvedRegion:
    target_id: str = "buy.max_price"
    live_client_region: dict[str, int] | None = None
    screen_region: dict[str, int] | None = None
    scale_x: float = 1.0
    scale_y: float = 1.0
    valid: bool = True
    warnings: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.live_client_region is None:
            self.live_client_region = {"x": 1350, "y": 425, "width": 200, "height": 30}
        if self.screen_region is None:
            self.screen_region = {"x": 1357, "y": 455, "width": 200, "height": 30}

    def to_dict(self) -> dict[str, object]:
        return {
            "target_id": self.target_id,
            "live_client_region": self.live_client_region,
            "screen_region": self.screen_region,
            "scale_x": self.scale_x,
            "scale_y": self.scale_y,
            "valid": self.valid,
            "warnings": list(self.warnings),
        }


@dataclass
class FakeReadResult:
    target_id: str
    success: bool = True
    parsed_price: int | None = 19_700_000_000_000
    confidence: float | None = 0.95
    raw_text: str = "19,700B"
    crop_saved_path: str | None = None
    message: str = "fake read"
    metadata: dict[str, object] | None = None

    def __post_init__(self) -> None:
        if self.metadata is None:
            self.metadata = {}

    def to_dict(self) -> dict[str, object]:
        return {
            "target_id": self.target_id,
            "success": self.success,
            "parsed_price": self.parsed_price,
            "confidence": self.confidence,
            "raw_text": self.raw_text,
            "crop_saved_path": self.crop_saved_path,
            "message": self.message,
            "metadata": self.metadata,
        }


@dataclass
class FakeCalibrationResult:
    target_id: str
    parsed_status: str = "parsed"
    parsed_type: str = "price_b_suffix"
    preprocess_mode: str = "from-profile"
    cleaned_text: str = "18,000B"
    parsed_values: dict[str, object] | None = None
    warnings: tuple[str, ...] = ()
    crop_path: str | None = None

    def __post_init__(self) -> None:
        if self.parsed_values is None:
            self.parsed_values = {"price_base_value": 18_000_000_000_000}

    def to_dict(self) -> dict[str, object]:
        return {
            "target_id": self.target_id,
            "parsed_status": self.parsed_status,
            "parsed_type": self.parsed_type,
            "preprocess_mode": self.preprocess_mode,
            "cleaned_text": self.cleaned_text,
            "parsed_values": self.parsed_values or {},
            "warnings": list(self.warnings),
            "crop_path": self.crop_path,
        }


class FakeReport:
    def __init__(self, workflow: str, targets: tuple[str, ...], preprocessing: str) -> None:
        self.workflow = workflow
        self.success = True
        self.metadata = {"preprocessing_mode": preprocessing}
        self.results = tuple(FakeReadResult(target_id=target) for target in targets)
        self.resolved_regions = tuple(FakeResolvedRegion(target_id=target) for target in targets)
        self.calibration_results = tuple(FakeCalibrationResult(target_id=target) for target in targets)
        self.calibration_summary = {"workflow": workflow, "diagnostic_only": True}

    def to_dict(self) -> dict[str, object]:
        return {
            "workflow": self.workflow,
            "success": self.success,
            "metadata": self.metadata,
            "results": [result.to_dict() for result in self.results],
            "resolved_regions": [region.to_dict() for region in self.resolved_regions],
            "calibration_results": [result.to_dict() for result in self.calibration_results],
            "calibration_summary": self.calibration_summary,
        }


class FakeFixedCoordinateOcrService:
    instances: list["FakeFixedCoordinateOcrService"] = []

    def __init__(self, **kwargs) -> None:  # type: ignore[no-untyped-def]
        self.kwargs = kwargs
        self.calls: list[dict[str, object]] = []
        FakeFixedCoordinateOcrService.instances.append(self)

    def capture_targets(self, target_ids, **kwargs):  # type: ignore[no-untyped-def]
        self.calls.append({"target_ids": tuple(target_ids), **kwargs})
        return FakeReport(str(kwargs.get("workflow", "all")), tuple(target_ids), str(kwargs.get("preprocessing_mode")))


class ExplodingFixedCoordinateOcrService:
    def __init__(self, **kwargs) -> None:  # type: ignore[no-untyped-def]
        raise AssertionError("FixedCoordinateOcrService should not be constructed in safe default modes.")


class ExplodingDpiAwarenessService:
    def __init__(self) -> None:
        raise AssertionError("DPI awareness should not be requested in safe non-live modes.")


class CheckFixedCoordinateOcrScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeFixedCoordinateOcrService.instances = []

    def test_default_mode_does_not_construct_service_or_capture(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = ExplodingFixedCoordinateOcrService
        script.DpiAwarenessService = ExplodingDpiAwarenessService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("No live capture was requested", text)
        self.assertIn("Supported fixed-coordinate targets", text)

    def test_dry_run_info_does_not_construct_service_or_capture(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = ExplodingFixedCoordinateOcrService
        script.DpiAwarenessService = ExplodingDpiAwarenessService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--dry-run-info"])

        self.assertEqual(exit_code, 0)
        self.assertIn("Click targets", output.getvalue())

    def test_validate_profile_reports_known_issues_without_constructing_service(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = ExplodingFixedCoordinateOcrService
        script.DpiAwarenessService = ExplodingDpiAwarenessService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--validate-profile"])

        text = output.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Fixed Profile Validation", text)
        self.assertIn("Status: READY", text)
        self.assertIn("sell.price_input_focus: READY", text)
        self.assertIn("buy.confirm_button: READY", text)
        self.assertIn("buy.order_table: READY", text)

    def test_live_mode_without_verify_or_normalize_fails_before_service(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = ExplodingFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--live-capture", "--engine", "fake"])

        self.assertEqual(exit_code, 1)
        self.assertIn("requires --verify-window or --normalize-window", output.getvalue())

    def test_live_mode_with_fake_service_uses_buy_targets(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([
                "--live-capture", "--verify-window", "--coordinate-mode", "physical",
                "--workflow", "buy", "--engine", "fake",
            ])

        self.assertEqual(exit_code, 0)
        service = FakeFixedCoordinateOcrService.instances[0]
        self.assertEqual(service.calls[0]["target_ids"], (
            "buy.max_price",
            "buy.price_input",
            "buy.order_table_last_row",
            "buy.order_table",
        ))
        self.assertIn("Report: READY workflow=buy", output.getvalue())
        self.assertEqual(service.kwargs["coordinate_mode"], "physical")
        self.assertIn("Coordinate mode: physical", output.getvalue())

    def test_live_mode_passes_loaded_1600_profile_size_to_service(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([
                "--live-capture",
                "--verify-window",
                "--coordinate-mode",
                "physical",
                "--target",
                "buy.max_price",
                "--engine",
                "fake",
                "--fixed-profile",
                "configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json",
            ])

        self.assertEqual(exit_code, 0)
        service = FakeFixedCoordinateOcrService.instances[0]
        self.assertEqual(service.kwargs["approved_client_width"], 1600)
        self.assertEqual(service.kwargs["approved_client_height"], 900)
        self.assertIn("Fixed client: 1600x900", output.getvalue())

    def test_preprocess_all_calls_service_for_each_mode(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(
                ["--live-capture", "--verify-window", "--workflow", "buy", "--engine", "fake", "--preprocess", "all"]
            )

        self.assertEqual(exit_code, 0)
        service = FakeFixedCoordinateOcrService.instances[0]
        self.assertGreater(len(service.calls), 1)
        self.assertIn("preprocess=grayscale", output.getvalue())

    def test_ocr_calibration_uses_critical_targets_and_profile_preprocessing(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([
                "--ocr-calibration",
                "--live-capture",
                "--verify-window",
                "--workflow",
                "buy",
                "--engine",
                "fake",
                "--preprocess",
                "from-profile",
                "--print-parsed-values",
            ])

        self.assertEqual(exit_code, 0)
        service = FakeFixedCoordinateOcrService.instances[0]
        self.assertEqual(service.calls[0]["target_ids"], (
            "buy.max_price", "buy.price_input", "buy.order_table_last_row",
        ))
        self.assertEqual(service.calls[0]["preprocessing_mode"], "from-profile")
        self.assertIn("Parsed calibration values", output.getvalue())
        self.assertIn("diagnostic_only", output.getvalue())

    def test_robust_ocr_flags_are_forwarded_to_service(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main([
                "--ocr-calibration",
                "--live-capture",
                "--verify-window",
                "--workflow",
                "buy",
                "--engine",
                "fake",
                "--robust-ocr",
                "--compare-ocr-configs",
                "--use-split-row-fallback",
                "--save-debug-candidates",
                "--max-candidates-per-target",
                "3",
            ])

        self.assertEqual(exit_code, 0)
        call = FakeFixedCoordinateOcrService.instances[0].calls[0]
        self.assertTrue(call["robust_ocr"])
        self.assertTrue(call["compare_ocr_configs"])
        self.assertTrue(call["use_split_row_fallback"])
        self.assertTrue(call["save_debug_candidates"])
        self.assertEqual(call["max_candidates_per_target"], 3)
        text = output.getvalue()
        self.assertIn("Robust OCR: yes", text)
        self.assertIn("Split row fallback: yes", text)

    def test_ocr_calibration_requires_verify_window(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = ExplodingFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(["--ocr-calibration", "--live-capture", "--normalize-window"])

        self.assertEqual(exit_code, 1)
        self.assertIn("requires --verify-window", output.getvalue())

    def test_output_json_is_written_only_when_requested(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        with tempfile.TemporaryDirectory() as temp_dir:
            output_path = Path(temp_dir) / "report.json"
            output = StringIO()

            with redirect_stdout(output):
                exit_code = script.main(
                    [
                        "--live-capture",
                        "--verify-window",
                        "--target",
                        "buy.max_price",
                        "--engine",
                        "fake",
                        "--output-json",
                        str(output_path),
                    ]
                )

            self.assertEqual(exit_code, 0)
            self.assertTrue(output_path.exists())
            data = json.loads(output_path.read_text(encoding="utf-8"))
            self.assertEqual(data["reports"][0]["results"][0]["target_id"], "buy.max_price")

    def test_print_resolved_regions_outputs_fixed_screen_region(self) -> None:
        script = load_script()
        script.FixedCoordinateOcrService = FakeFixedCoordinateOcrService
        output = StringIO()

        with redirect_stdout(output):
            exit_code = script.main(
                ["--live-capture", "--verify-window", "--target", "buy.max_price", "--print-resolved-regions"]
            )

        self.assertEqual(exit_code, 0)
        self.assertIn("screen=(1357,455,200,30)", output.getvalue())

    def test_source_safety_has_no_real_automation_dependencies(self) -> None:
        source = Path("scripts/check_fixed_coordinate_ocr.py").read_text(encoding="utf-8")
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "PopupDetector",
            "popup_detector",
            "OpenProcess",
            "packet",
            "inject",
            "hook",
        )
        for token in forbidden:
            with self.subTest(token=token):
                self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
