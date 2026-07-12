from __future__ import annotations

from pathlib import Path
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.ocr.fixed_coordinate_ocr import FixedCoordinateOcrService, fake_text_by_region_for_profile
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect


PROFILE_PATH = Path("configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json")


class FakeWindowProvider:
    def __init__(self) -> None:
        self.candidate = GameWindowCandidate(
            hwnd=3016886,
            title="FC ONLINE",
            class_name="FIFAKC",
            process_id=2222,
            process_name="fczf.exe",
            window_rect=GameWindowRect(left=0, top=0, right=1935, bottom=1117),
            client_bounds=GameClientBounds(
                rect=GameWindowRect(left=0, top=0, right=1920, bottom=1080),
                origin_x=7,
                origin_y=30,
            ),
            visible=True,
            minimized=False,
        )

    def enumerate_windows(self, *, include_hidden: bool = False):  # type: ignore[no-untyped-def]
        return (self.candidate,)

    def get_window(self, hwnd: int):  # type: ignore[no-untyped-def]
        return self.candidate if hwnd == self.candidate.hwnd else None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        return True


class FakeScreenCaptureService:
    def __init__(self) -> None:
        self.calls = 0

    def capture_full_screen(self) -> ImageFrame:
        self.calls += 1
        width = 2200
        height = 1300
        return ImageFrame(
            data=b"\x00\x00\x00\xff" * width * height,
            width=width,
            height=height,
            pixel_format="BGRA",
            metadata={"source": "integration_fake_capture"},
        )


class FakeOcrService:
    def __init__(self, text_by_region: dict[str, str]) -> None:
        self.text_by_region = text_by_region

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        text = self.text_by_region.get(region_name, "diagnostic text")
        return [
            OcrResult(
                raw_text=text,
                normalized_text=text.strip() or None,
                numeric_value=None,
                confidence=0.91,
                region_name=region_name,
                engine_name="fake",
            )
        ]


class FixedCoordinateOcrIntegrationTests(unittest.TestCase):
    def test_fixed_profile_loads_and_resolves_local_to_screen_regions_without_scaling(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)

        resolved = profile.resolve_region(
            "buy.max_price",
            live_client_width=1920,
            live_client_height=1080,
            client_origin_x=7,
            client_origin_y=30,
        )

        self.assertEqual(profile.profile_id, "fc_online_1920x1080_physical_fixed")
        self.assertEqual(profile.coordinate_space, "game_client_physical_pixels")
        self.assertEqual(resolved.live_client_region, {"x": 1350, "y": 425, "width": 200, "height": 30})
        self.assertEqual(resolved.screen_region, {"x": 1357, "y": 455, "width": 200, "height": 30})
        self.assertEqual(resolved.metadata["coordinate_scaling"], "none")
        self.assertIn("buy.confirm_button", profile.click_targets)

        validation = profile.validate_profile()
        self.assertTrue(validation.ocr_regions_ready)
        self.assertTrue(validation.ready)

    def test_buy_workflow_runs_with_project_profile_fake_window_capture_and_ocr(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        service = FixedCoordinateOcrService(
            profile=profile,
            screen_capture_service=FakeScreenCaptureService(),  # type: ignore[arg-type]
            ocr_service=FakeOcrService(fake_text_by_region_for_profile(profile)),  # type: ignore[arg-type]
            window_provider=FakeWindowProvider(),  # type: ignore[arg-type]
            selected_engine="fake",
            engine_status={"engine": "fake", "available": True, "message": "fake"},
        )

        report = service.capture_workflow("buy", verify_window=True)

        self.assertTrue(report.success)
        self.assertEqual([result.target_id for result in report.results], [
            "buy.max_price",
            "buy.price_input",
            "buy.order_table_last_row",
            "buy.order_table",
        ])
        self.assertEqual(report.results[0].parsed_price, 19_700_000_000_000)
        self.assertTrue(report.calibration_summary["buy"]["price_input_matches_max_price"])
        self.assertTrue(report.calibration_summary["buy"]["buy_success_condition_preview"]["quantity_less_than_5"])

    def test_sell_workflow_runs_with_project_profile_fake_window_capture_and_ocr(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        service = FixedCoordinateOcrService(
            profile=profile,
            screen_capture_service=FakeScreenCaptureService(),  # type: ignore[arg-type]
            ocr_service=FakeOcrService(fake_text_by_region_for_profile(profile)),  # type: ignore[arg-type]
            window_provider=FakeWindowProvider(),  # type: ignore[arg-type]
            selected_engine="fake",
            engine_status={"engine": "fake", "available": True, "message": "fake"},
        )

        report = service.capture_workflow("sell", verify_window=True)

        self.assertTrue(report.success)
        self.assertEqual([result.target_id for result in report.results], [
            "sell.min_price",
            "sell.price_input",
            "sell.order_table_first_row",
            "sell.order_table",
        ])
        self.assertEqual(report.results[0].parsed_price, 635_000_000_000)

    def test_direct_row_calibration_reports_buy_and_sell_values_with_fake_ocr(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(PROFILE_PATH)
        service = FixedCoordinateOcrService(
            profile=profile,
            screen_capture_service=FakeScreenCaptureService(),  # type: ignore[arg-type]
            ocr_service=FakeOcrService({
                "buy.max_price": "18,000B",
                "buy.price_input": "18,000,000,000,000",
                "buy.order_table_last_row": "18,000B 4",
                "sell.min_price": "689,000B",
                "sell.price_input": "689,000,000,000,000",
                "sell.order_table_first_row": "2 689,000B",
            }),  # type: ignore[arg-type]
            window_provider=FakeWindowProvider(),  # type: ignore[arg-type]
            selected_engine="fake",
            engine_status={"engine": "fake", "available": True, "message": "fake"},
        )

        buy = service.capture_targets(
            ("buy.max_price", "buy.price_input", "buy.order_table_last_row"),
            workflow="buy",
            preprocessing_mode="from-profile",
        )
        sell = service.capture_targets(
            ("sell.min_price", "sell.price_input", "sell.order_table_first_row"),
            workflow="sell",
            preprocessing_mode="from-profile",
        )

        self.assertTrue(buy.success)
        self.assertEqual(buy.calibration_results[2].parsed_values["order_quantity_value"], 4)
        self.assertTrue(buy.calibration_summary["buy"]["buy_success_condition_preview"]["price_equals_current_max_price"])
        self.assertTrue(sell.success)
        self.assertEqual(sell.calibration_results[2].parsed_values["order_price_b_value"], 689_000)
        self.assertTrue(sell.calibration_summary["sell"]["sell_success_condition_preview"]["quantity_less_than_3"])

    def test_source_safety_for_fixed_coordinate_files(self) -> None:
        paths = (
            Path("src/fc_auto/ocr/fixed_coordinate_ocr.py"),
            Path("src/fc_auto/window/fixed_coordinate_profile.py"),
            Path("scripts/check_fixed_coordinate_ocr.py"),
        )
        forbidden = (
            "ActionExecutor",
            "pyautogui",
            "pynput",
            "PopupDetector",
            "popup_detector",
            "process injection",
            "packet inspection",
            "anti-cheat bypass",
        )
        for path in paths:
            source = path.read_text(encoding="utf-8")
            for token in forbidden:
                with self.subTest(path=path, token=token):
                    self.assertNotIn(token, source)


if __name__ == "__main__":
    unittest.main()
