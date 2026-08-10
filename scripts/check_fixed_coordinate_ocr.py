from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.fixed_coordinate_ocr import (
    DEFAULT_FIXED_PROFILE_PATH,
    FixedCoordinateOcrService,
    calibration_targets_for_workflow,
    fake_text_by_region_for_profile,
    targets_for_workflow,
)
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory, SUPPORTED_OCR_BACKENDS
from fc_auto.ocr.ocr_preprocessing import SUPPORTED_OCR_PREPROCESSING_MODES, expand_preprocessing_modes
from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.dpi_awareness import DpiAwarenessService, SUPPORTED_COORDINATE_MODES
from fc_auto.window.game_window import GameWindowError


DEFAULT_CROP_OUTPUT_DIR = REPO_ROOT / "exports" / "captures"


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Run fixed-profile coordinate capture-to-OCR diagnostics.")
    parser.add_argument("--dry-run-info", action="store_true", help="Print guidance and supported fixed targets.")
    parser.add_argument("--validate-profile", action="store_true", help="Validate profile coordinates without capture.")
    parser.add_argument("--print-profile-summary", action="store_true", help="Print profile validation summary.")
    parser.add_argument("--ocr-calibration", action="store_true", help="Parse critical OCR values diagnostically.")
    parser.add_argument("--compare-preprocessing", action="store_true", help="Run all preprocessing modes.")
    parser.add_argument("--print-parsed-values", action="store_true", help="Print parsed calibration values and summary.")
    parser.add_argument("--robust-ocr", action="store_true", help="Run parser-scored OCR candidate selection.")
    parser.add_argument("--compare-ocr-configs", action="store_true", help="Try expanded target-specific Tesseract configs.")
    parser.add_argument("--use-split-row-fallback", action="store_true", help="Split order rows into price/quantity subregions if direct OCR fails.")
    parser.add_argument("--save-debug-candidates", action="store_true", help="Write OCR candidate diagnostics under exports/diagnostics.")
    parser.add_argument("--max-candidates-per-target", type=int, help="Limit OCR config candidates per target.")
    parser.add_argument(
        "--coordinate-mode",
        choices=SUPPORTED_COORDINATE_MODES,
        help="Coordinate interpretation. Defaults to the selected profile's coordinate space.",
    )
    parser.add_argument(
        "--confirm-physical-capture-coordinates",
        action="store_true",
        help="Explicitly confirm that the capture backend uses physical screen coordinates.",
    )
    parser.add_argument("--live-capture", action="store_true", help="Explicitly capture the current screen.")
    parser.add_argument("--title-contains", default="FC ONLINE", help="Window title substring to find.")
    parser.add_argument(
        "--workflow",
        choices=("favorite", "buy", "sell", "all"),
        default="all",
        help="Fixed-coordinate target group to inspect.",
    )
    parser.add_argument("--target", action="append", dest="targets", help="Fixed-coordinate target id to inspect.")
    parser.add_argument(
        "--engine",
        choices=SUPPORTED_OCR_BACKENDS,
        default="none",
        help="OCR backend to use. Defaults to none/unconfigured.",
    )
    parser.add_argument(
        "--preprocess",
        choices=SUPPORTED_OCR_PREPROCESSING_MODES + ("from-profile", "all"),
        default="none",
        help="In-memory OCR preprocessing mode.",
    )
    parser.add_argument(
        "--fixed-profile",
        default=str(REPO_ROOT / DEFAULT_FIXED_PROFILE_PATH),
        help="Fixed coordinate profile JSON path.",
    )
    parser.add_argument("--normalize-window", action="store_true", help="Move/resize only when explicitly supplied.")
    parser.add_argument("--verify-window", action="store_true", help="Verify the current client size before capture.")
    parser.add_argument("--desired-client-width", type=int, default=1920)
    parser.add_argument("--desired-client-height", type=int, default=1080)
    parser.add_argument("--desired-window-left", type=int, default=0)
    parser.add_argument("--desired-window-top", type=int, default=0)
    parser.add_argument("--tolerance-px", type=int, default=5)
    parser.add_argument(
        "--save-crops",
        action="store_true",
        help="Save diagnostic crops under exports/captures. No assets are modified.",
    )
    parser.add_argument(
        "--crop-output-dir",
        default=str(DEFAULT_CROP_OUTPUT_DIR),
        help="Directory for --save-crops output.",
    )
    parser.add_argument(
        "--debug-candidates-output-dir",
        default=str(REPO_ROOT / "exports" / "diagnostics"),
        help="Directory for --save-debug-candidates output.",
    )
    parser.add_argument("--output-json", help="Optional report JSON output path.")
    parser.add_argument("--print-resolved-regions", action="store_true", help="Print fixed local and screen regions.")
    parser.add_argument("--scan-table-rows", action="store_true", help="Include full table diagnostic targets.")
    parser.add_argument("--tesseract-cmd", help="Optional path to the native Tesseract executable.")
    args = parser.parse_args(argv)

    try:
        profile = FixedCoordinateProfile.load_from_path(args.fixed_profile)
        profile.validate_fixed_client_profile(
            expected_width=profile.reference_client_width,
            expected_height=profile.reference_client_height,
        )
        coordinate_mode = profile.validate_coordinate_mode(args.coordinate_mode or profile.coordinate_mode)
    except GameWindowError as exc:
        print(f"Fixed profile error: {exc}")
        return 1

    if args.targets:
        targets = tuple(args.targets)
    elif args.ocr_calibration:
        targets = calibration_targets_for_workflow(args.workflow)
    else:
        targets = targets_for_workflow(args.workflow, scan_table_rows=args.scan_table_rows)
    if args.compare_preprocessing or args.preprocess == "all":
        preprocessing_modes = expand_preprocessing_modes("all")
    elif args.preprocess == "from-profile":
        preprocessing_modes = ("from-profile",)
    else:
        preprocessing_modes = expand_preprocessing_modes(args.preprocess)
    validation_report = profile.validate_profile()

    _print_header(args, profile, targets, preprocessing_modes, coordinate_mode)

    if args.validate_profile:
        _print_profile_validation(validation_report)
        return 0

    if args.dry_run_info or not args.live_capture:
        if not args.live_capture:
            print("\nNo live capture was requested.")
        print("Use --live-capture to explicitly capture the current screen.")
        print("Use --verify-window to check the current FC Online client before capture.")
        print("Use --normalize-window to move/resize the outer window before capture.")
        print("Manual precondition: open FC Online and the target screen yourself.")
        print("Click targets in the profile are stored for later review only; this script never clicks or types.")
        _print_targets(profile)
        if args.print_profile_summary:
            _print_profile_validation(validation_report)
        return 0

    if not args.verify_window and not args.normalize_window:
        print("\nFixed-coordinate live OCR requires --verify-window or --normalize-window.")
        print("No capture was attempted.")
        return 1
    if args.ocr_calibration and not args.verify_window:
        print("\nOCR calibration live mode requires --verify-window. Window normalization remains separate.")
        print("No capture was attempted.")
        return 1

    dpi_service = DpiAwarenessService()
    dpi_awareness = dpi_service.request_process_awareness()
    physical_capture_compatible = dpi_awareness.enabled or args.confirm_physical_capture_coordinates
    print(f"DPI awareness: {'enabled' if dpi_awareness.enabled else 'not enabled'} via {dpi_awareness.method}")
    print(f"DPI awareness message: {dpi_awareness.message}")
    print(f"Physical capture coordinates: {'confirmed' if physical_capture_compatible else 'unconfirmed'}")

    backend_factory = OcrBackendFactory(
        fake_text_by_region=fake_text_by_region_for_profile(profile),
        tesseract_cmd=args.tesseract_cmd,
    )
    backend_result = backend_factory.create_service(args.engine)
    _print_backend_status(backend_factory, backend_result)

    service = FixedCoordinateOcrService(
        profile=profile,
        fixed_profile_path=args.fixed_profile,
        ocr_service=backend_result.ocr_service,
        ocr_service_factory=lambda tesseract_config: backend_factory.create_service(
            args.engine,
            tesseract_config=tesseract_config,
        ).ocr_service,
        selected_engine=backend_result.selected_engine,
        engine_status=backend_result.status.to_dict(),
        preprocessing_mode=preprocessing_modes[0],
        coordinate_mode=coordinate_mode,
        dpi_awareness_service=dpi_service,
        dpi_awareness_result=dpi_awareness,
        physical_capture_compatible=physical_capture_compatible,
        approved_client_width=profile.reference_client_width,
        approved_client_height=profile.reference_client_height,
    )

    reports = []
    try:
        for mode in preprocessing_modes:
            reports.append(
                service.capture_targets(
                    targets,
                    workflow=args.workflow,
                    title_contains=args.title_contains,
                    verify_window=args.verify_window,
                    normalize_window=args.normalize_window,
                    desired_client_width=args.desired_client_width,
                    desired_client_height=args.desired_client_height,
                    desired_window_left=args.desired_window_left,
                    desired_window_top=args.desired_window_top,
                    tolerance_px=args.tolerance_px,
                    preprocessing_mode=mode,
                    save_crops=args.save_crops,
                    crop_output_dir=args.crop_output_dir,
                    robust_ocr=args.robust_ocr,
                    compare_ocr_configs=args.compare_ocr_configs,
                    use_split_row_fallback=args.use_split_row_fallback,
                    save_debug_candidates=args.save_debug_candidates,
                    debug_candidates_output_dir=args.debug_candidates_output_dir,
                    max_candidates_per_target=args.max_candidates_per_target,
                )
            )
    except SuppliedImageOcrError as exc:
        print(f"\nFixed-coordinate OCR error: {exc}")
        return 1

    for report in reports:
        _print_report(
            report,
            print_resolved_regions=args.print_resolved_regions,
            print_parsed_values=args.print_parsed_values or args.ocr_calibration,
        )

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps({"reports": [report.to_dict() for report in reports]}, indent=2),
            encoding="utf-8",
        )
        print(f"\nWrote fixed-coordinate OCR report JSON: {_display_path(output_path)}")
    return 0


def _print_header(
    args,
    profile: FixedCoordinateProfile,
    targets: tuple[str, ...],
    modes: tuple[str, ...],
    coordinate_mode: str,
) -> None:
    print("Fixed Profile Coordinate OCR Diagnostic")
    print("Mode: no capture unless --live-capture is supplied; no clicks, typing, or action execution.")
    print(f"Profile: {profile.profile_id}")
    print(f"Fixed client: {profile.reference_client_width}x{profile.reference_client_height}")
    print(f"Coordinate space: {profile.coordinate_space}")
    print(f"Coordinate mode: {coordinate_mode}")
    print("Coordinate scaling: none")
    print(f"Title contains: {args.title_contains}")
    print(f"Workflow: {args.workflow}")
    print(f"Targets: {', '.join(targets)}")
    print(f"Preprocessing modes: {', '.join(modes)}")
    print(f"Live capture requested: {'yes' if args.live_capture else 'no'}")
    print(f"Verify window: {'yes' if args.verify_window else 'no'}")
    print(f"Normalize window: {'yes' if args.normalize_window else 'no'}")
    print(f"Desired client: {args.desired_client_width}x{args.desired_client_height}")
    print(f"Save crops: {'yes' if args.save_crops else 'no'}")
    print(f"OCR calibration: {'yes' if args.ocr_calibration else 'no'}")
    print(f"Robust OCR: {'yes' if args.robust_ocr else 'no'}")
    print(f"Compare OCR configs: {'yes' if args.compare_ocr_configs else 'no'}")
    print(f"Split row fallback: {'yes' if args.use_split_row_fallback else 'no'}")
    print(f"Save debug candidates: {'yes' if args.save_debug_candidates else 'no'}")
    if args.save_crops:
        print(f"Crop output directory: {_display_path(Path(args.crop_output_dir))}")
    if args.save_debug_candidates:
        print(f"Debug candidates directory: {_display_path(Path(args.debug_candidates_output_dir))}")


def _print_backend_status(backend_factory: OcrBackendFactory, backend_result) -> None:  # type: ignore[no-untyped-def]
    print(f"Requested engine: {backend_result.requested_engine}")
    print(f"Selected engine: {backend_result.selected_engine}")
    print(f"Engine availability: {'available' if backend_result.available else 'unavailable'}")
    print(f"Engine message: {backend_result.status.message}")
    print("Backend status:")
    for status in backend_factory.list_statuses().values():
        selected = " (selected)" if status.engine == backend_result.status.engine else ""
        availability = "available" if status.available else "unavailable"
        print(f"  {status.engine}: {availability}{selected} - {status.message}")


def _print_targets(profile: FixedCoordinateProfile) -> None:
    print("\nSupported fixed-coordinate targets:")
    for target_id, region in profile.regions.items():
        expected = f" expected={region.expected_text!r}" if region.expected_text else ""
        print(
            f"  {target_id}: legacy={region.legacy_id} rect=({region.x},{region.y},{region.width},{region.height})"
            f" status={region.status} enabled={str(region.enabled).lower()}{expected}"
        )
    print("\nStored click targets (not executed by this diagnostic):")
    for target_id, target in profile.click_targets.items():
        bbox = f" bbox={target.bbox}" if target.bbox is not None else ""
        print(
            f"  {target_id}: legacy={target.legacy_id} center=({target.center_x},{target.center_y})"
            f" status={target.status} enabled={str(target.enabled).lower()}{bbox}"
        )


def _print_profile_validation(report) -> None:  # type: ignore[no-untyped-def]
    print("\nFixed Profile Validation")
    print(f"Status: {'READY' if report.ready else 'NOT_READY'}")
    print(f"OCR regions ready: {'yes' if report.ocr_regions_ready else 'no'}")
    print(f"Coordinate space: {report.metadata.get('coordinate_space')}")
    counts = report.status_counts
    print(
        "Counts: "
        f"ready={counts['ready']} review_needed={counts['review_needed']} not_ready={counts['not_ready']}"
    )
    for finding in report.findings:
        warnings = f" warnings={' | '.join(finding.warnings)}" if finding.warnings else ""
        print(
            f"  {finding.category} {finding.target_id}: {finding.status.upper()} "
            f"valid={str(finding.valid).lower()} - {finding.message}{warnings}"
        )


def _print_report(
    report,
    *,
    print_resolved_regions: bool,
    print_parsed_values: bool = False,
) -> None:  # type: ignore[no-untyped-def]
    status = "READY" if report.success else "REVIEW"
    mode = report.metadata.get("preprocessing_mode", "unknown")
    print(f"\nReport: {status} workflow={report.workflow} preprocess={mode} targets={len(report.results)}")
    dpi = report.metadata.get("dpi", {})
    if dpi:
        print(
            f"DPI: hwnd_dpi={dpi.get('hwnd_dpi')} scale={dpi.get('dpi_scale')} "
            f"mode={dpi.get('coordinate_mode')} geometry={dpi.get('geometry_space')} "
            f"virtualized={str(dpi.get('dpi_virtualized')).lower()}"
        )
        print(
            f"Raw client size: {dpi.get('raw_client_size')} "
            f"estimated physical client size: {dpi.get('estimated_physical_client_size')}"
        )
        if dpi.get("warning"):
            print(f"DPI warning: {dpi['warning']}")
    if print_resolved_regions:
        print("Resolved regions:")
        for region in report.resolved_regions:
            live = region.live_client_region
            screen = region.screen_region
            print(
                f"  {region.target_id}: local-physical=({live['x']},{live['y']},{live['width']},{live['height']}) "
                f"screen=({screen['x']},{screen['y']},{screen['width']},{screen['height']}) "
                f"coordinate_mode={dpi.get('coordinate_mode', 'unknown')} dpi_scale={dpi.get('dpi_scale', 1.0)} "
                f"valid={str(region.valid).lower()} warnings={list(region.warnings)} "
                "scale=(1.000000,1.000000)"
            )
    for result in report.results:
        parsed = f" parsed={result.parsed_price}" if result.parsed_price is not None else ""
        confidence = f" confidence={result.confidence:.3f}" if result.confidence is not None else ""
        raw = f" raw={result.raw_text!r}" if result.raw_text else ""
        crop = f" crop={result.crop_saved_path}" if result.crop_saved_path else ""
        warning = result.metadata.get("warning")
        warning_text = f" warning={warning!r}" if warning else ""
        print(
            f"  {result.target_id}: {'OK' if result.success else 'NOT READY'}"
            f"{parsed}{confidence}{raw}{crop}{warning_text} - {result.message}"
        )
    if print_parsed_values:
        print("Parsed calibration values:")
        for result in report.calibration_results:
            tesseract_config_id = getattr(result, "tesseract_config_id", None)
            parse_source = getattr(result, "parse_source", "not_parsed")
            confidence = getattr(result, "confidence", None)
            candidates = getattr(result, "candidates", ())
            print(
                f"  {result.target_id}: status={result.parsed_status} type={result.parsed_type} "
                f"preprocess={result.preprocess_mode} config={tesseract_config_id} "
                f"source={parse_source} confidence={confidence} cleaned={result.cleaned_text!r} "
                f"values={result.parsed_values} warnings={list(result.warnings)} crop={result.crop_path}"
            )
            if candidates:
                print(f"    candidates={len(candidates)} selected_config={tesseract_config_id}")
        print(f"Calibration summary: {report.calibration_summary}")


def _display_path(path: Path) -> Path | str:
    if not path.is_absolute() or not path.exists():
        return path
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
