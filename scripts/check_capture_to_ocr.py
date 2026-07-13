from __future__ import annotations

from argparse import ArgumentParser
import json
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.capture.dynamic_region_resolver import (
    DynamicRegionResolutionReport,
    DynamicRegionResolver,
    DynamicRegionResolverError,
    StaticReferenceAnchorStrategy,
    parent_region_for_child,
    parse_live_parent_spec,
    write_resolution_overlay_svg,
)
from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.capture_to_ocr import CaptureToOcrDryRunService, targets_for_workflow
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory, SUPPORTED_OCR_BACKENDS
from fc_auto.ocr.ocr_preprocessing import SUPPORTED_OCR_PREPROCESSING_MODES, expand_preprocessing_modes
from fc_auto.ocr.read_contracts import OcrReadContractRegistry
from fc_auto.safety.region_config_loader import RegionConfigLoader


DEFAULT_REGION_CONFIG = REPO_ROOT / "configs" / "regions" / "fc_online_regions.example.yaml"
DEFAULT_CROP_OUTPUT_DIR = REPO_ROOT / "exports" / "captures"
DEFAULT_OVERLAY_OUTPUT_DIR = REPO_ROOT / "exports" / "diagnostics"


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Run live capture-to-OCR dry-run diagnostics.")
    parser.add_argument("--live-capture", action="store_true", help="Explicitly capture the current screen.")
    parser.add_argument("--dry-run-info", action="store_true", help="Print safety guidance and supported targets.")
    parser.add_argument("--target", action="append", dest="targets", help="OCR contract target to capture and read.")
    parser.add_argument(
        "--workflow",
        choices=("buy", "sell", "all"),
        default="all",
        help="Workflow target group to include when --target is not supplied.",
    )
    parser.add_argument(
        "--engine",
        choices=SUPPORTED_OCR_BACKENDS,
        default="none",
        help="OCR backend to use. Defaults to none/unconfigured.",
    )
    parser.add_argument(
        "--preprocess",
        choices=SUPPORTED_OCR_PREPROCESSING_MODES + ("all",),
        default="none",
        help="In-memory OCR preprocessing mode.",
    )
    parser.add_argument(
        "--save-crops",
        action="store_true",
        help="Save diagnostic OCR crops under exports/captures. No assets are modified.",
    )
    parser.add_argument(
        "--dynamic-regions",
        action="store_true",
        help="Resolve OCR regions from a live parent anchor instead of fixed reference coordinates.",
    )
    parser.add_argument(
        "--anchor-mode",
        choices=("static", "manual", "template"),
        default="static",
        help="Dynamic parent anchor mode. static uses reference parent bounds; manual uses --live-parent.",
    )
    parser.add_argument(
        "--live-parent",
        action="append",
        default=[],
        help="Manual live parent bounds as REGION_ID:x,y,width,height, for example B01:100,200,1360,742.",
    )
    parser.add_argument(
        "--save-overlay",
        action="store_true",
        help="Save a diagnostic SVG overlay under exports/diagnostics when dynamic regions are enabled.",
    )
    parser.add_argument(
        "--overlay-output-dir",
        default=str(DEFAULT_OVERLAY_OUTPUT_DIR),
        help="Directory for --save-overlay output.",
    )
    parser.add_argument(
        "--crop-output-dir",
        default=str(DEFAULT_CROP_OUTPUT_DIR),
        help="Directory for --save-crops output.",
    )
    parser.add_argument(
        "--output-json",
        help="Optional path for writing the dry-run report JSON. No file is written unless provided.",
    )
    parser.add_argument(
        "--region-config",
        default=str(DEFAULT_REGION_CONFIG),
        help="Read-only region config path.",
    )
    parser.add_argument(
        "--monitor-index",
        type=int,
        default=0,
        help="Monitor index for live capture. 0 captures the full virtual screen; 1+ captures a monitor.",
    )
    args = parser.parse_args(argv)

    registry = OcrReadContractRegistry()
    targets = tuple(args.targets) if args.targets else targets_for_workflow(args.workflow)
    preprocessing_modes = expand_preprocessing_modes(args.preprocess)
    backend_factory = OcrBackendFactory()
    backend_result = backend_factory.create_service(args.engine)

    _print_header(args, backend_factory, backend_result, targets, preprocessing_modes)

    if args.dry_run_info or not args.live_capture:
        if not args.live_capture:
            print("\nNo live capture was requested.")
        print("Use --live-capture to explicitly capture the current screen for OCR diagnostics.")
        print("Manual precondition: open the target FC Online screen yourself before running live capture.")
        print("The script never clicks, types, calls action execution, or runs BUY/SELL workflows.")
        _print_targets(registry)
        return 0

    try:
        dynamic_reports: tuple[DynamicRegionResolutionReport, ...] = ()
        resolved_regions = None
        if args.dynamic_regions:
            dynamic_reports = _resolve_dynamic_regions(args, registry, targets)
            resolved_regions = _merge_resolved_regions(dynamic_reports)
            _print_dynamic_reports(dynamic_reports)
            if args.save_overlay:
                overlay_path = write_resolution_overlay_svg(dynamic_reports, args.overlay_output_dir)
                print(f"\nWrote dynamic region overlay: {_display_path(overlay_path)}")

        service = CaptureToOcrDryRunService(
            ocr_service=backend_result.ocr_service,
            region_config_path=args.region_config,
            registry=registry,
            selected_engine=backend_result.selected_engine,
            engine_status=backend_result.status.to_dict(),
            preprocessing_mode=preprocessing_modes[0],
        )
        reports = [
            service.capture_targets(
                targets,
                workflow=args.workflow,
                monitor_index=args.monitor_index,
                preprocessing_mode=mode,
                save_crops=args.save_crops,
                crop_output_dir=args.crop_output_dir,
                resolved_regions=resolved_regions,
            )
            for mode in preprocessing_modes
        ]
    except (SuppliedImageOcrError, DynamicRegionResolverError) as exc:
        print(f"\nCapture-to-OCR error: {exc}")
        return 1

    for report in reports:
        _print_report(report)

    if args.output_json:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps({"reports": [report.to_dict() for report in reports]}, indent=2),
            encoding="utf-8",
        )
        print(f"\nWrote capture-to-OCR report JSON: {_display_path(output_path)}")

    return 0


def _print_header(args, backend_factory, backend_result, targets, preprocessing_modes) -> None:  # type: ignore[no-untyped-def]
    print("Capture-to-OCR Dry-Run Diagnostic")
    print("Mode: live capture only when --live-capture is supplied; no clicks, typing, or workflow execution.")
    print(f"Live capture requested: {'yes' if args.live_capture else 'no'}")
    print(f"Workflow: {args.workflow}")
    print(f"Targets: {', '.join(targets)}")
    print(f"Requested engine: {backend_result.requested_engine}")
    print(f"Selected engine: {backend_result.selected_engine}")
    print(f"Engine availability: {'available' if backend_result.available else 'unavailable'}")
    print(f"Engine message: {backend_result.status.message}")
    print(f"Preprocessing modes: {', '.join(preprocessing_modes)}")
    print(f"Dynamic regions: {'yes' if args.dynamic_regions else 'no'}")
    if args.dynamic_regions:
        print(f"Anchor mode: {args.anchor_mode}")
        if args.live_parent:
            print(f"Live parent specs: {', '.join(args.live_parent)}")
    print(f"Save crops: {'yes' if args.save_crops else 'no'}")
    if args.save_crops:
        print(f"Crop output directory: {_display_path(Path(args.crop_output_dir))}")
    print("Backend status:")
    for status in backend_factory.list_statuses().values():
        selected = " (selected)" if status.engine == backend_result.status.engine else ""
        availability = "available" if status.available else "unavailable"
        print(f"  {status.engine}: {availability}{selected} - {status.message}")


def _print_targets(registry: OcrReadContractRegistry) -> None:
    print("\nSupported capture-to-OCR targets:")
    for contract in registry.all():
        print(
            f"  {contract.key}: region={contract.region_id} "
            f"workflow={contract.workflow_type} value_type={contract.value_type}"
        )


def _resolve_dynamic_regions(args, registry: OcrReadContractRegistry, targets: tuple[str, ...]) -> tuple[DynamicRegionResolutionReport, ...]:  # type: ignore[no-untyped-def]
    if args.anchor_mode == "template":
        raise DynamicRegionResolverError(
            "Template anchor mode is not implemented for this dry-run diagnostic; use static or manual anchors."
        )
    regions = RegionConfigLoader().load_from_path(args.region_config)
    resolver = DynamicRegionResolver(regions)
    manual_live_parents = dict(parse_live_parent_spec(spec) for spec in args.live_parent)
    needed_children_by_parent: dict[str, list[str]] = {}
    for target in targets:
        contract = registry.get(target)
        parent_region_id = parent_region_for_child(contract.region_id)
        needed_children_by_parent.setdefault(parent_region_id, []).append(contract.region_id)

    anchor_strategy = StaticReferenceAnchorStrategy(manual_live_parents)
    reports: list[DynamicRegionResolutionReport] = []
    for parent_region_id, child_ids in needed_children_by_parent.items():
        if args.anchor_mode == "manual" and parent_region_id not in manual_live_parents:
            raise DynamicRegionResolverError(
                f"Manual dynamic region mode requires --live-parent for {parent_region_id}."
            )
        live_parent = anchor_strategy.resolve(regions[parent_region_id])
        reports.append(
            resolver.resolve_children(
                parent_region_id,
                tuple(dict.fromkeys(child_ids)),
                live_parent,
                workflow=_workflow_for_parent(parent_region_id),
            )
        )
    return tuple(reports)


def _merge_resolved_regions(reports: tuple[DynamicRegionResolutionReport, ...]):  # type: ignore[no-untyped-def]
    merged = {}
    for report in reports:
        merged.update(report.resolved_safe_regions())
    return merged


def _print_dynamic_reports(reports: tuple[DynamicRegionResolutionReport, ...]) -> None:
    print("\nDynamic region resolution:")
    for report in reports:
        live = report.live_parent
        print(
            f"  parent={report.parent_region_id} live=({live.x},{live.y},{live.width},{live.height}) "
            f"source={live.source}"
        )
        for result in report.results:
            region = result.resolved_region
            clamp = " clamped" if region.clamped else ""
            print(
                f"    {result.child_region_id}: resolved=({region.x},{region.y},{region.width},{region.height}) "
                f"scale=({region.scale_x:.4f},{region.scale_y:.4f}){clamp}"
            )


def _workflow_for_parent(parent_region_id: str) -> str:
    if parent_region_id == "B01":
        return "buy"
    if parent_region_id == "S01":
        return "sell"
    if parent_region_id == "R01":
        return "favorite"
    return "custom"


def _print_report(report) -> None:  # type: ignore[no-untyped-def]
    status = "READY" if report.success else "REVIEW"
    mode = report.metadata.get("preprocessing_mode", "unknown")
    print(f"\nReport: {status} workflow={report.workflow} preprocess={mode} targets={len(report.results)}")
    for result in report.results:
        parsed = f" parsed={result.parsed_price}" if result.parsed_price is not None else ""
        confidence = f" confidence={result.confidence:.3f}" if result.confidence is not None else ""
        raw = f" raw={result.raw_text!r}" if result.raw_text else ""
        crop = f" crop={result.crop_saved_path}" if result.crop_saved_path else ""
        print(
            f"  {result.target_id}: {'OK' if result.success else 'NOT READY'} "
            f"region={result.region_id}{parsed}{confidence}{raw}{crop} - {result.message}"
        )


def _display_path(path: Path) -> Path | str:
    if not path.is_absolute() or not path.exists():
        return path
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
