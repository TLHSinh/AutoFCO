from __future__ import annotations

import json
from pathlib import Path
import tempfile
import unittest

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.fixed_coordinate_ocr import (
    FixedCoordinateOcrService,
    OcrCandidateConfig,
    build_ocr_candidate_result,
    build_ocr_calibration_summary,
    calibration_targets_for_workflow,
    clean_ocr_text_with_warnings,
    parse_calibration_price,
    parse_direct_order_row,
    parse_quantity,
    prices_equivalent,
    select_best_ocr_candidate,
    tesseract_candidate_configs_for_expected_type,
    targets_for_workflow,
)
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory
from fc_auto.ocr.ocr_result import OcrResult
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.dpi_awareness import DpiAwarenessService
from fc_auto.window.game_window import GameClientBounds, GameWindowCandidate, GameWindowRect


def make_profile_dict() -> dict[str, object]:
    return {
        "profile_id": "test_1920x1080_fixed",
        "coordinate_space": "game_client",
        "client_width": 1920,
        "client_height": 1080,
        "regions": {
            "favorite.sell_player_button": {
                "legacy_id": "S01",
                "x": 1436,
                "y": 940,
                "width": 199,
                "height": 42,
                "expected_text": "Ban",
            },
            "favorite.buy_player_button": {
                "legacy_id": "S02",
                "x": 1217,
                "y": 940,
                "width": 199,
                "height": 42,
                "expected_text": "Mua cau thu",
            },
            "favorite.player_rows": {"legacy_id": "S03", "x": 240, "y": 241, "width": 601, "height": 686},
            "favorite.player_count": {"legacy_id": "S21", "x": 716, "y": 942, "width": 101, "height": 35},
            "buy.max_price": {"legacy_id": "B01", "x": 1438, "y": 414, "width": 110, "height": 40},
            "buy.price_input": {"legacy_id": "B02", "x": 1218, "y": 518, "width": 328, "height": 52},
            "buy.order_table_last_row": {
                "legacy_id": "B03",
                "x": 867,
                "y": 519,
                "width": 202,
                "height": 24,
            },
            "buy.order_table": {"legacy_id": "B08", "x": 761, "y": 313, "width": 308, "height": 430},
            "sell.min_price": {"legacy_id": "S01", "x": 1478, "y": 428, "width": 82, "height": 42},
            "sell.price_input": {"legacy_id": "S02", "x": 1276, "y": 615, "width": 271, "height": 52},
            "sell.order_table_first_row": {
                "legacy_id": "S03",
                "x": 761,
                "y": 591,
                "width": 308,
                "height": 25,
            },
            "sell.order_table": {"legacy_id": "S08", "x": 761, "y": 361, "width": 308, "height": 430},
        },
        "click_targets": {
            "buy_confirm_button": {"legacy_id": "BTN01", "center_x": 1235, "center_y": 833},
            "sell_confirm_button": {"legacy_id": "BTN01", "center_x": 1242, "center_y": 880},
        },
        "table_contracts": {
            "buy": {"table_target": "buy.order_table"},
            "sell": {"table_target": "sell.order_table"},
        },
        "preprocess_hints": {"buy.max_price": "grayscale_scale_2x"},
        "expected_text_hints": {"buy.max_price": "19,700B"},
    }


def make_candidate(
    *,
    hwnd: int = 100,
    client_width: int = 1920,
    client_height: int = 1080,
    origin_x: int = 7,
    origin_y: int = 30,
    visible: bool = True,
    minimized: bool | None = False,
) -> GameWindowCandidate:
    return GameWindowCandidate(
        hwnd=hwnd,
        title="FC ONLINE",
        class_name="FIFAKC",
        process_id=2222,
        process_name="fczf.exe",
        window_rect=GameWindowRect(left=0, top=0, right=client_width + 15, bottom=client_height + 37),
        client_bounds=GameClientBounds(
            rect=GameWindowRect(left=0, top=0, right=client_width, bottom=client_height),
            origin_x=origin_x,
            origin_y=origin_y,
        ),
        visible=visible,
        minimized=minimized,
    )


def make_frame(width: int = 2200, height: int = 1300) -> ImageFrame:
    return ImageFrame(
        data=b"\x00\x00\x00\xff" * width * height,
        width=width,
        height=height,
        pixel_format="BGRA",
        metadata={"source": "fake_full_screen"},
    )


class FakeWindowProvider:
    def __init__(self, candidate: GameWindowCandidate | None = None, after: GameWindowCandidate | None = None) -> None:
        self.candidate = candidate or make_candidate()
        self.after = after
        self.move_resize_calls: list[dict[str, int]] = []

    def enumerate_windows(self, *, include_hidden: bool = False):  # type: ignore[no-untyped-def]
        if not include_hidden and not self.candidate.visible:
            return ()
        return (self.candidate,)

    def get_window(self, hwnd: int):  # type: ignore[no-untyped-def]
        if self.after is not None and self.after.hwnd == hwnd:
            return self.after
        return self.candidate if self.candidate.hwnd == hwnd else None

    def move_resize_window(self, hwnd: int, left: int, top: int, width: int, height: int) -> bool:
        self.move_resize_calls.append({"hwnd": hwnd, "left": left, "top": top, "width": width, "height": height})
        return True


class FakeScreenCaptureService:
    def __init__(self, frame: ImageFrame | None = None) -> None:
        self.frame = frame or make_frame()
        self.full_screen_calls = 0

    def capture_full_screen(self) -> ImageFrame:
        self.full_screen_calls += 1
        return self.frame


class FakeOcrService:
    def __init__(self, text_by_region: dict[str, str]) -> None:
        self.text_by_region = text_by_region
        self.calls: list[tuple[str, int, int]] = []

    def recognize(self, frame: ImageFrame, *, region_name: str) -> list[OcrResult]:
        self.calls.append((region_name, frame.width, frame.height))
        text = self.text_by_region.get(region_name, "")
        return [
            OcrResult(
                raw_text=text,
                normalized_text=text.strip() or None,
                numeric_value=None,
                confidence=0.95,
                region_name=region_name,
                engine_name="fake",
            )
        ]


def make_service(
    *,
    profile: FixedCoordinateProfile | None = None,
    capture: FakeScreenCaptureService | None = None,
    ocr: FakeOcrService | None = None,
    provider: FakeWindowProvider | None = None,
    dpi_service: DpiAwarenessService | None = None,
    physical_capture_compatible: bool = False,
    approved_client_width: int | None = None,
    approved_client_height: int | None = None,
) -> FixedCoordinateOcrService:
    return FixedCoordinateOcrService(
        profile=profile or FixedCoordinateProfile.from_dict(make_profile_dict()),
        screen_capture_service=capture or FakeScreenCaptureService(),  # type: ignore[arg-type]
        ocr_service=ocr,  # type: ignore[arg-type]
        window_provider=provider or FakeWindowProvider(),  # type: ignore[arg-type]
        selected_engine="fake" if ocr is not None else "none",
        engine_status={"engine": "fake" if ocr is not None else "none", "available": True, "message": "fake"},
        coordinate_mode="physical",
        dpi_awareness_service=dpi_service or DpiAwarenessService(platform_name="win32", dpi_reader=lambda hwnd: 96),
        physical_capture_compatible=physical_capture_compatible,
        approved_client_width=approved_client_width,
        approved_client_height=approved_client_height,
    )


class FixedCoordinateOcrTests(unittest.TestCase):
    def test_load_fixed_coordinate_profile_from_dict_and_path(self) -> None:
        profile = FixedCoordinateProfile.from_dict(make_profile_dict())
        self.assertEqual(profile.profile_id, "test_1920x1080_fixed")
        self.assertIn("buy.max_price", profile.regions)

        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / "profile.json"
            import json

            path.write_text(json.dumps(make_profile_dict()), encoding="utf-8")
            loaded = FixedCoordinateProfile.load_from_path(path)

        self.assertEqual(loaded.reference_client_width, 1920)
        self.assertEqual(loaded.reference_client_height, 1080)
        loaded.validate_fixed_client_profile()

    def test_reject_non_1920x1080_profile_for_fixed_ocr(self) -> None:
        data = make_profile_dict()
        data["client_width"] = 1280
        data["client_height"] = 720
        data["regions"] = {"buy.max_price": {"legacy_id": "B01", "x": 100, "y": 100, "width": 50, "height": 20}}
        data["click_targets"] = {"buy_confirm_button": {"legacy_id": "BTN01", "center_x": 120, "center_y": 120}}
        profile = FixedCoordinateProfile.from_dict(data)

        with self.assertRaisesRegex(Exception, "1920x1080"):
            profile.validate_fixed_client_profile()

    def test_service_accepts_registry_approved_1600_profile_size(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            Path("configs/fixed_profiles/fc_online_1600x900_physical.laptop_1080p_scale125.derived.fixed.json")
        )
        service = make_service(
            profile=profile,
            provider=FakeWindowProvider(candidate=make_candidate(client_width=1600, client_height=900)),
            capture=FakeScreenCaptureService(make_frame(width=1800, height=1000)),
            ocr=FakeOcrService({"buy.max_price": "18,900B"}),
            physical_capture_compatible=True,
            approved_client_width=1600,
            approved_client_height=900,
        )

        report = service.capture_targets(("buy.max_price",), verify_window=True)

        self.assertTrue(report.success)
        self.assertEqual(report.results[0].target_id, "buy.max_price")
        self.assertEqual(report.metadata["profile_client_size"], {"width": 1600, "height": 900})

    def test_reject_malformed_profile_and_out_of_bounds_region(self) -> None:
        with self.assertRaisesRegex(Exception, "profile_id"):
            FixedCoordinateProfile.from_dict({"reference_client": {"width": 1920, "height": 1080}, "regions": {}})

        data = make_profile_dict()
        data["regions"] = {"bad": {"x": 1900, "y": 0, "width": 40, "height": 10}}
        with self.assertRaisesRegex(Exception, "exceeds reference client bounds"):
            FixedCoordinateProfile.from_dict(data)

    def test_convert_local_region_to_screen_region_without_scaling(self) -> None:
        profile = FixedCoordinateProfile.from_dict(make_profile_dict())

        resolved = profile.resolve_region(
            "buy.max_price",
            live_client_width=1920,
            live_client_height=1080,
            client_origin_x=7,
            client_origin_y=30,
        )

        self.assertEqual(resolved.live_client_region, {"x": 1438, "y": 414, "width": 110, "height": 40})
        self.assertEqual(resolved.screen_region, {"x": 1445, "y": 444, "width": 110, "height": 40})
        self.assertEqual(resolved.scale_x, 1.0)
        self.assertEqual(resolved.scale_y, 1.0)
        self.assertEqual(resolved.metadata["coordinate_scaling"], "none")

    def test_click_targets_are_preserved_but_not_executed(self) -> None:
        profile = FixedCoordinateProfile.from_dict(make_profile_dict())

        self.assertEqual(profile.click_targets["buy_confirm_button"].center_x, 1235)
        self.assertEqual(profile.click_targets["sell_confirm_button"].legacy_id, "BTN01")

    def test_workflow_target_groups_select_expected_targets(self) -> None:
        self.assertEqual(targets_for_workflow("favorite"), (
            "favorite.player_rows_area",
            "favorite.buy_open_button",
            "favorite.sell_open_button",
        ))
        self.assertEqual(targets_for_workflow("buy"), (
            "buy.max_price",
            "buy.price_input",
            "buy.order_table_last_row",
            "buy.order_table",
        ))
        self.assertEqual(targets_for_workflow("sell"), (
            "sell.min_price",
            "sell.price_input",
            "sell.order_table_first_row",
            "sell.order_table",
        ))
        self.assertIn("sell.order_table_first_row", targets_for_workflow("all"))

    def test_calibrated_profile_uses_direct_rows_without_table_scanning_blocker(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
        )

        report = profile.validate_profile()
        findings = {(item.category, item.target_id): item for item in report.findings}

        self.assertTrue(report.ready)
        self.assertTrue(report.ocr_regions_ready)
        self.assertEqual(findings[("click_target", "sell.price_input_focus")].status, "ready")
        self.assertEqual(profile.click_targets["sell.price_input_focus"].center_y, 640)
        self.assertEqual(findings[("click_target", "buy.confirm_button")].status, "ready")
        self.assertEqual(findings[("table_contract", "buy.order_table")].status, "ready")
        self.assertEqual(findings[("table_contract", "sell.order_table")].status, "ready")
        self.assertEqual(findings[("table_contract", "buy.order_table")].metadata["validation_level"], "info")

    def test_live_mode_requires_verify_or_normalize(self) -> None:
        with self.assertRaisesRegex(SuppliedImageOcrError, "verify-window or --normalize-window"):
            make_service(ocr=FakeOcrService({"buy.max_price": "19,700B"})).capture_targets(
                ("buy.max_price",),
                verify_window=False,
                normalize_window=False,
            )

    def test_live_mode_with_fake_window_capture_and_ocr(self) -> None:
        capture = FakeScreenCaptureService()
        ocr = FakeOcrService({"buy.max_price": "19,700B"})

        report = make_service(capture=capture, ocr=ocr).capture_targets(
            ("buy.max_price",),
            verify_window=True,
        )

        self.assertTrue(report.success)
        self.assertEqual(capture.full_screen_calls, 1)
        self.assertEqual(report.results[0].parsed_price, 19_700_000_000_000)
        self.assertEqual(ocr.calls, [("buy.max_price", 110, 40)])

    def test_live_mode_with_mismatched_client_size_does_not_capture(self) -> None:
        capture = FakeScreenCaptureService()
        provider = FakeWindowProvider(candidate=make_candidate(client_width=1280, client_height=720))

        with self.assertRaisesRegex(SuppliedImageOcrError, "do not match the fixed profile"):
            make_service(
                capture=capture,
                ocr=FakeOcrService({"buy.max_price": "19,700B"}),
                provider=provider,
            ).capture_targets(("buy.max_price",), verify_window=True)

        self.assertEqual(capture.full_screen_calls, 0)

    def test_logical_1280x720_at_150_percent_can_use_physical_profile_only_with_compatible_capture(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
        )
        capture = FakeScreenCaptureService()
        dpi_service = DpiAwarenessService(platform_name="win32", dpi_reader=lambda hwnd: 144)
        service = make_service(
            profile=profile,
            capture=capture,
            ocr=FakeOcrService({"buy.max_price": "19,700B"}),
            provider=FakeWindowProvider(candidate=make_candidate(client_width=1280, client_height=720)),
            dpi_service=dpi_service,
            physical_capture_compatible=True,
        )

        report = service.capture_targets(("buy.max_price",), verify_window=True)

        self.assertTrue(report.success)
        self.assertEqual(report.metadata["dpi"]["dpi_scale"], 1.5)
        self.assertTrue(report.metadata["dpi"]["dpi_virtualized"])
        self.assertEqual(report.metadata["dpi"]["estimated_physical_client_size"], {"width": 1920, "height": 1080})
        self.assertEqual(report.resolved_regions[0].screen_region, {"x": 1360, "y": 480, "width": 200, "height": 30})

    def test_logical_physical_fallback_fails_without_capture_compatibility(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
        )
        capture = FakeScreenCaptureService()

        with self.assertRaisesRegex(SuppliedImageOcrError, "physical screen-capture backend"):
            make_service(
                profile=profile,
                capture=capture,
                ocr=FakeOcrService({"buy.max_price": "19,700B"}),
                provider=FakeWindowProvider(candidate=make_candidate(client_width=1280, client_height=720)),
                dpi_service=DpiAwarenessService(platform_name="win32", dpi_reader=lambda hwnd: 144),
            ).capture_targets(("buy.max_price",), verify_window=True)

        self.assertEqual(capture.full_screen_calls, 0)

    def test_physical_profile_coordinates_and_validation_findings(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
        )
        findings = {(item.category, item.target_id): item for item in profile.validate_profile().findings}

        self.assertEqual(profile.coordinate_space, "game_client_physical_pixels")
        self.assertEqual(profile.coordinate_mode, "physical")
        self.assertTrue(all(item.valid for item in findings.values() if item.category == "ocr_region"))
        self.assertEqual(findings[("ocr_region", "sell.price_input")].status, "ready")
        self.assertEqual(findings[("click_target", "sell.price_input_focus")].status, "ready")
        self.assertEqual(profile.click_targets["sell.price_input_focus"].center_y, 640)
        self.assertEqual(findings[("click_target", "buy.confirm_button")].status, "ready")
        self.assertEqual(findings[("table_contract", "buy.order_table")].status, "ready")
        self.assertEqual(findings[("table_contract", "sell.order_table")].status, "ready")

    def test_t108a_refreshed_physical_profile_coordinates_are_ready(self) -> None:
        path = Path("configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json")
        raw_profile = json.loads(path.read_text(encoding="utf-8"))
        profile = FixedCoordinateProfile.load_from_path(path)
        findings = {(item.category, item.target_id): item for item in profile.validate_profile().findings}

        self.assertEqual(raw_profile["metadata"]["coordinate_scaling"], "none")
        self.assertEqual(profile.coordinate_space, "game_client_physical_pixels")
        self.assertEqual(profile.reference_client_width, 1920)
        self.assertEqual(profile.reference_client_height, 1080)

        for target_id, region in raw_profile["regions"].items():
            with self.subTest(region=target_id):
                for field in ("x", "y", "width", "height"):
                    self.assertIs(type(region[field]), int)
                self.assertGreater(region["width"], 0)
                self.assertGreater(region["height"], 0)
                self.assertLessEqual(region["x"] + region["width"], 1920)
                self.assertLessEqual(region["y"] + region["height"], 1080)

        for target_id, target in raw_profile["click_targets"].items():
            with self.subTest(click_target=target_id):
                self.assertIs(type(target["click_x"]), int)
                self.assertIs(type(target["click_y"]), int)
                for field in ("bbox_x", "bbox_y", "bbox_width", "bbox_height"):
                    if field in target:
                        self.assertIs(type(target[field]), int)

        expected_regions = {
            "favorite.player_rows_area": {"x": 240, "y": 290, "width": 820, "height": 640},
            "favorite.player_row_01": {"x": 240, "y": 290, "width": 820, "height": 49},
            "favorite.player_row_02": {"x": 240, "y": 340, "width": 820, "height": 49},
            "favorite.player_row_03": {"x": 240, "y": 390, "width": 820, "height": 49},
            "favorite.player_row_04": {"x": 240, "y": 440, "width": 820, "height": 49},
            "buy.max_price": {"x": 1350, "y": 435, "width": 200, "height": 30},
            "buy.price_input": {"x": 1125, "y": 533, "width": 425, "height": 50},
            "buy.order_table": {"x": 760, "y": 355, "width": 310, "height": 400},
            "buy.order_table_last_row": {"x": 760, "y": 530, "width": 310, "height": 20},
        }
        for target_id, expected in expected_regions.items():
            with self.subTest(target_id=target_id):
                region = profile.regions[target_id]
                self.assertEqual(
                    {"x": region.x, "y": region.y, "width": region.width, "height": region.height},
                    expected,
                )
                self.assertEqual(findings[("ocr_region", target_id)].status, "ready")

        for index in range(1, 5):
            target_id = f"favorite.player_row_{index:02d}"
            row = profile.regions[target_id]
            click = profile.click_targets[target_id]
            with self.subTest(row_click=target_id):
                self.assertLessEqual(row.x, click.center_x)
                self.assertLess(click.center_x, row.right)
                self.assertLessEqual(row.y, click.center_y)
                self.assertLess(click.center_y, row.bottom)
                self.assertEqual(findings[("click_target", target_id)].status, "ready")

        expected_clicks = {
            "favorite.buy_open_button": (1320, 960, {"x": 1215, "y": 940, "width": 200, "height": 42}),
            "buy.confirm_button": (1240, 865, {"x": 1135, "y": 840, "width": 200, "height": 42}),
            "buy.cancel_button": (1445, 865, {"x": 1350, "y": 840, "width": 200, "height": 42}),
        }
        for target_id, (x, y, bbox) in expected_clicks.items():
            click = profile.click_targets[target_id]
            with self.subTest(click_bbox=target_id):
                self.assertEqual((click.center_x, click.center_y), (x, y))
                self.assertEqual(click.bbox, bbox)
                self.assertLessEqual(bbox["x"], x)
                self.assertLess(x, bbox["x"] + bbox["width"])
                self.assertLessEqual(bbox["y"], y)
                self.assertLess(y, bbox["y"] + bbox["height"])
                self.assertEqual(findings[("click_target", target_id)].status, "ready")

        self.assertFalse(raw_profile["table_contracts"]["buy.order_table"]["row_scanning_enabled"])
        self.assertFalse(raw_profile["table_contracts"]["sell.order_table"]["row_scanning_enabled"])
        self.assertEqual(
            raw_profile["table_contracts"]["buy.order_table"]["direct_diagnostic_target"],
            "buy.order_table_last_row",
        )

    def test_calibration_target_groups_use_direct_rows(self) -> None:
        self.assertEqual(calibration_targets_for_workflow("buy"), (
            "buy.max_price", "buy.price_input", "buy.order_table_last_row",
        ))
        self.assertEqual(calibration_targets_for_workflow("sell"), (
            "sell.min_price", "sell.price_input", "sell.order_table_first_row",
        ))

    def test_parse_buy_and_sell_direct_rows_with_strict_token_order(self) -> None:
        buy = parse_direct_order_row("buy.order_table_last_row", "18,000B 10")
        sell = parse_direct_order_row("sell.order_table_first_row", "15 689,000B")

        self.assertTrue(buy.valid)
        self.assertEqual(buy.order_price_b_value, 18_000)
        self.assertEqual(buy.order_price_base_value, 18_000_000_000_000)
        self.assertEqual(buy.order_quantity_value, 10)
        self.assertTrue(sell.valid)
        self.assertEqual(sell.order_quantity_value, 15)
        self.assertEqual(sell.order_price_b_value, 689_000)
        self.assertEqual(sell.order_price_base_value, 689_000_000_000_000)
        self.assertFalse(parse_direct_order_row("buy.order_table_last_row", "10 18,000B").valid)
        self.assertFalse(parse_direct_order_row("sell.order_table_first_row", "18,000B 10").valid)

    def test_parse_buy_direct_row_with_new_compact_currency_units(self) -> None:
        decimal_b = parse_direct_order_row("buy.order_table_last_row", "1.22B 2")
        million = parse_direct_order_row("buy.order_table_last_row", "680M 3")

        self.assertTrue(decimal_b.valid)
        self.assertEqual(decimal_b.order_price_base_value, 1_220_000_000)
        self.assertTrue(million.valid)
        self.assertEqual(million.order_price_base_value, 680_000_000)
        self.assertTrue(prices_equivalent("1.22B", "1,220M"))

    def test_tesseract_config_generation_for_expected_types(self) -> None:
        price_b = tesseract_candidate_configs_for_expected_type("price_b_suffix")[0]
        full_numeric = tesseract_candidate_configs_for_expected_type("price_full_numeric")[0]
        quantity = tesseract_candidate_configs_for_expected_type("quantity")[0]

        self.assertIn("--psm 7", price_b.tesseract_config)
        self.assertIn("0123456789,.BM", price_b.tesseract_config)
        self.assertIn("0123456789,", full_numeric.tesseract_config)
        self.assertIn("0123456789", quantity.tesseract_config)
        self.assertNotIn(",B", quantity.tesseract_config)
        self.assertGreater(len(tesseract_candidate_configs_for_expected_type("quantity", expanded=True)), 1)

    def test_candidate_scoring_prefers_parsed_expected_type_over_confident_noise(self) -> None:
        parsed = build_ocr_candidate_result(
            target_id="buy.max_price",
            preprocess_mode="grayscale_scale_2x",
            config=OcrCandidateConfig("price_b_suffix_psm7", "price_b_suffix", "--psm 7"),
            raw_text="18,900B",
            confidence=0.70,
        )
        noise = build_ocr_candidate_result(
            target_id="buy.max_price",
            preprocess_mode="grayscale_scale_2x",
            config=OcrCandidateConfig("price_b_suffix_psm8", "price_b_suffix", "--psm 8"),
            raw_text="326",
            confidence=0.99,
        )

        best = select_best_ocr_candidate("buy.max_price", (noise, parsed))
        self.assertIsNotNone(best)
        self.assertEqual(best.raw_text, "18,900B")

    def test_price_input_accepts_full_numeric_or_b_suffix_candidates(self) -> None:
        full_numeric = build_ocr_candidate_result(
            target_id="sell.price_input",
            preprocess_mode="grayscale_scale_2x",
            config=OcrCandidateConfig("full_numeric_psm7", "price_full_numeric", "--psm 7"),
            raw_text="38,300,000,000,000",
            confidence=0.80,
        )
        b_suffix = build_ocr_candidate_result(
            target_id="sell.price_input",
            preprocess_mode="grayscale_scale_2x",
            config=OcrCandidateConfig("price_b_suffix_psm7", "price_b_suffix", "--psm 7"),
            raw_text="38,300B",
            confidence=0.79,
        )

        self.assertEqual(full_numeric.parse_status, "parsed")
        self.assertEqual(b_suffix.parse_status, "parsed")
        self.assertTrue(full_numeric.score > 10_000)
        self.assertTrue(b_suffix.score > 10_000)

    def test_cleanup_preserves_raw_text_and_reports_warnings(self) -> None:
        cleaned, warnings = clean_ocr_text_with_warnings("18, 000 B", target_id="buy.max_price")

        self.assertEqual(cleaned, "18,000B")
        self.assertTrue(any("Removed unexpected spaces" in warning for warning in warnings))

    def test_calibration_price_quantity_placeholder_and_equivalence_helpers(self) -> None:
        b_price = parse_calibration_price("40,900B")
        full_price = parse_calibration_price("40,900,000,000,000")

        self.assertEqual(b_price.b_value, 40_900)
        self.assertEqual(b_price.base_value, 40_900_000_000_000)
        self.assertEqual(full_price.base_value, 40_900_000_000_000)
        self.assertEqual(parse_quantity("15"), 15)
        self.assertTrue(prices_equivalent("18,000B", "18,000,000,000,000"))
        self.assertFalse(prices_equivalent("-", "18,000B"))
        self.assertEqual(parse_direct_order_row("buy.order_table_last_row", "-").status, "placeholder")

    def test_buy_and_sell_calibration_summaries_are_diagnostic(self) -> None:
        buy_report = make_service(ocr=FakeOcrService({
            "buy.max_price": "18,000B",
            "buy.price_input": "18,000,000,000,000",
            "buy.order_table_last_row": "18,000B 4",
        })).capture_targets(calibration_targets_for_workflow("buy"), workflow="buy", verify_window=True)
        sell_report = make_service(ocr=FakeOcrService({
            "sell.min_price": "689,000B",
            "sell.price_input": "689,000,000,000,000",
            "sell.order_table_first_row": "2 689,000B",
        })).capture_targets(calibration_targets_for_workflow("sell"), workflow="sell", verify_window=True)

        buy = buy_report.calibration_summary["buy"]
        sell = sell_report.calibration_summary["sell"]
        self.assertTrue(buy["price_input_matches_max_price"])
        self.assertTrue(buy["buy_success_condition_preview"]["price_equals_current_max_price"])
        self.assertTrue(buy["buy_success_condition_preview"]["quantity_less_than_5"])
        self.assertTrue(sell["price_input_matches_min_price"])
        self.assertTrue(sell["sell_success_condition_preview"]["price_equals_current_min_price"])
        self.assertTrue(sell["sell_success_condition_preview"]["quantity_less_than_3"])
        self.assertTrue(buy_report.to_dict()["calibration_summary"]["diagnostic_only"])

    def test_buy_split_row_fallback_combines_price_and_quantity_subregions(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
        )
        report = make_service(
            profile=profile,
            ocr=FakeOcrService({
                "buy.max_price": "18,000B",
                "buy.price_input": "18,000,000,000,000",
                "buy.order_table_last_row": "326",
                "buy.order_table_last_row.price": "18,000B",
                "buy.order_table_last_row.quantity": "4",
            }),
        ).capture_targets(
            ("buy.order_table_last_row",),
            workflow="buy",
            verify_window=True,
            robust_ocr=True,
            use_split_row_fallback=True,
        )

        result = report.calibration_results[0]
        self.assertTrue(report.success)
        self.assertEqual(result.parse_source, "split_fallback")
        self.assertEqual(result.parsed_values["order_price_raw"], "18,000B")
        self.assertEqual(result.parsed_values["order_quantity_value"], 4)

    def test_sell_split_row_fallback_combines_quantity_and_price_subregions(self) -> None:
        profile = FixedCoordinateProfile.load_from_path(
            "configs/fixed_profiles/fc_online_1920x1080_physical.fixed.json"
        )
        report = make_service(
            profile=profile,
            ocr=FakeOcrService({
                "sell.order_table_first_row": "689,000B 15",
                "sell.order_table_first_row.quantity": "15",
                "sell.order_table_first_row.price": "689,000B",
            }),
        ).capture_targets(
            ("sell.order_table_first_row",),
            workflow="sell",
            verify_window=True,
            robust_ocr=True,
            use_split_row_fallback=True,
        )

        result = report.calibration_results[0]
        self.assertTrue(report.success)
        self.assertEqual(result.parse_source, "split_fallback")
        self.assertEqual(result.parsed_values["order_quantity_value"], 15)
        self.assertEqual(result.parsed_values["order_price_b_value"], 689_000)

    def test_save_debug_candidates_writes_only_to_requested_export_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "exports" / "diagnostics"
            report = make_service(ocr=FakeOcrService({"buy.max_price": "18,900B"})).capture_targets(
                ("buy.max_price",),
                workflow="buy",
                verify_window=True,
                robust_ocr=True,
                save_debug_candidates=True,
                debug_candidates_output_dir=output_dir,
            )

            debug_path = Path(report.results[0].metadata["debug_candidates_path"])
            self.assertTrue(debug_path.exists())
            self.assertTrue(debug_path.is_relative_to(output_dir))
            self.assertNotIn("assets", debug_path.parts)
            self.assertEqual(report.calibration_results[0].candidates[0].raw_text, "18,900B")

    def test_normalize_window_moves_only_when_requested(self) -> None:
        provider = FakeWindowProvider(after=make_candidate(origin_y=30))

        report = make_service(
            ocr=FakeOcrService({"buy.max_price": "19,700B"}),
            provider=provider,
        ).capture_targets(
            ("buy.max_price",),
            verify_window=False,
            normalize_window=True,
        )

        self.assertTrue(report.success)
        self.assertEqual(len(provider.move_resize_calls), 1)
        self.assertTrue(report.metadata["normalize_window"])

    def test_save_crops_writes_only_to_requested_output_path(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            output_dir = Path(temp_dir) / "exports" / "captures"
            report = make_service(ocr=FakeOcrService({"buy.max_price": "19,700B"})).capture_targets(
                ("buy.max_price",),
                save_crops=True,
                crop_output_dir=output_dir,
            )

            crop_path = Path(report.results[0].crop_saved_path or "")
            self.assertTrue(crop_path.exists())
            self.assertTrue(crop_path.is_relative_to(output_dir))
            self.assertNotIn("assets", crop_path.parts)

    def test_ocr_backend_unavailable_reports_cleanly(self) -> None:
        backend = OcrBackendFactory(module_checker=lambda name: False).create_service("paddle")
        report = FixedCoordinateOcrService(
            profile=FixedCoordinateProfile.from_dict(make_profile_dict()),
            screen_capture_service=FakeScreenCaptureService(),  # type: ignore[arg-type]
            window_provider=FakeWindowProvider(),  # type: ignore[arg-type]
            ocr_service=backend.ocr_service,
            selected_engine=backend.selected_engine,
            engine_status=backend.status.to_dict(),
        ).capture_targets(("buy.max_price",), verify_window=True)

        self.assertFalse(report.success)
        self.assertIn("unavailable", report.results[0].message)
        self.assertEqual(report.results[0].metadata["selected_engine"], "paddle")

    def test_price_input_warning_is_reported_without_clicking(self) -> None:
        report = make_service(ocr=FakeOcrService({"buy.price_input": "19,700B"})).capture_targets(
            ("buy.price_input",),
            verify_window=True,
        )

        self.assertTrue(report.success)
        self.assertIn("selected/highlighted", report.results[0].metadata["warning"])

    def test_result_to_dict_is_stable(self) -> None:
        report = make_service(ocr=FakeOcrService({"buy.max_price": "19,700B"})).capture_targets(
            ("buy.max_price",),
            verify_window=True,
        )

        data = report.to_dict()

        self.assertEqual(data["workflow"], "all")
        self.assertEqual(data["results"][0]["target_id"], "buy.max_price")
        self.assertEqual(data["resolved_regions"][0]["screen_region"], {"x": 1445, "y": 444, "width": 110, "height": 40})
        self.assertEqual(data["resolved_regions"][0]["metadata"]["coordinate_scaling"], "none")
        self.assertEqual(data["crop_qa"][0]["target_id"], "buy.max_price")
        self.assertTrue(data["crop_qa"][0]["valid"])
        self.assertTrue(data["metadata"]["fixed_coordinate_ocr"])

    def test_source_safety_has_no_action_executor_or_input_dependencies(self) -> None:
        source = Path("src/fc_auto/ocr/fixed_coordinate_ocr.py").read_text(encoding="utf-8")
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
