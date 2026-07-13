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
from fc_auto.ocr.ocr_calibration_report import (
    OcrCalibrationReportService,
    targets_for_workflow,
)
from fc_auto.ocr.ocr_backend_factory import OcrBackendFactory, SUPPORTED_OCR_BACKENDS
from fc_auto.ocr.ocr_ground_truth import (
    OcrGroundTruthComparisonService,
    expectation_from_assignment,
    load_ground_truth_file,
    merge_expectations,
)
from fc_auto.ocr.ocr_preprocessing import SUPPORTED_OCR_PREPROCESSING_MODES, expand_preprocessing_modes
from fc_auto.ocr.read_contracts import OcrReadContractRegistry
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline


DEFAULT_TARGETS = (
    "buy.max_price",
    "buy.price_input",
    "buy.order_table_last_row",
    "sell.min_price",
    "sell.price_input",
    "sell.order_table_first_row",
)


def main(argv: list[str] | None = None) -> int:
    parser = ArgumentParser(description="Run supplied-image OCR calibration diagnostics.")
    parser.add_argument("images", nargs="*", help="Optional supplied image paths to inspect.")
    parser.add_argument("--image", action="append", dest="image_options", help="Supplied image path to inspect.")
    parser.add_argument("--target", action="append", dest="targets", help="OCR contract target to read.")
    parser.add_argument("--all-targets", action="store_true", help="Read all supported OCR targets.")
    parser.add_argument(
        "--engine",
        choices=SUPPORTED_OCR_BACKENDS,
        default="none",
        help="OCR backend to use. Defaults to none/unconfigured.",
    )
    parser.add_argument("--list-targets", action="store_true", help="List supported OCR target IDs and exit.")
    parser.add_argument(
        "--region-config",
        default=str(REPO_ROOT / "configs" / "regions" / "fc_online_regions.example.yaml"),
        help="Read-only region config path.",
    )
    parser.add_argument(
        "--preprocess",
        choices=SUPPORTED_OCR_PREPROCESSING_MODES + ("all",),
        default="none",
        help="In-memory OCR preprocessing mode. Use all to compare every mode.",
    )
    parser.add_argument(
        "--compare-preprocessing",
        action="store_true",
        help="Run every preprocessing mode for each selected target.",
    )
    parser.add_argument("--report", action="store_true", help="Build a multi-target OCR calibration report.")
    parser.add_argument(
        "--workflow",
        choices=("buy", "sell", "all"),
        default="all",
        help="Workflow target group to include when --report is used.",
    )
    parser.add_argument(
        "--output-json",
        help="Optional path for writing the calibration report JSON. No file is written unless this is provided.",
    )
    parser.add_argument("--ground-truth", help="Optional JSON file with expected OCR values.")
    parser.add_argument(
        "--expected-target",
        action="append",
        dest="expected_targets",
        help="Inline expected value using target=value. Numeric values are treated as parsed prices.",
    )
    parser.add_argument(
        "--compare-ground-truth",
        action="store_true",
        help="Compare multi-target report results with ground-truth expectations.",
    )
    args = parser.parse_args(argv)

    registry = OcrReadContractRegistry()
    if args.list_targets:
        _print_targets(registry)
        return 0

    option_images = tuple(Path(path) for path in (args.image_options or ()))
    positional_images = tuple(Path(path) for path in args.images)
    image_paths = option_images + positional_images
    if (args.report or args.compare_ground_truth) and not args.targets and not args.all_targets:
        targets = targets_for_workflow(args.workflow)
    else:
        targets = DEFAULT_TARGETS if args.all_targets or not args.targets else tuple(args.targets)
    try:
        expectations = _load_expectations(args.ground_truth, tuple(args.expected_targets or ()))
    except SuppliedImageOcrError as exc:
        print(f"Ground-truth error: {exc}")
        return 1
    preprocessing_modes = expand_preprocessing_modes(args.preprocess, compare=args.compare_preprocessing)
    backend_factory = OcrBackendFactory()
    backend_result = backend_factory.create_service(args.engine)
    pipeline = SuppliedImageOcrPipeline(
        ocr_service=backend_result.ocr_service,
        region_config_path=args.region_config,
        registry=registry,
        selected_engine=backend_result.selected_engine,
        engine_status=backend_result.status.to_dict(),
        preprocessing_mode=preprocessing_modes[0],
    )
    report_service = OcrCalibrationReportService(pipeline=pipeline, registry=registry)

    print("Supplied-Image OCR Calibration Diagnostic")
    print("Mode: supplied/local images only; no live capture, clicks, keyboard input, or workflow execution.")
    print(f"Requested engine: {backend_result.requested_engine}")
    print(f"Selected engine: {backend_result.selected_engine}")
    print(f"Engine availability: {'available' if backend_result.available else 'unavailable'}")
    print(f"Engine message: {backend_result.status.message}")
    print(f"Preprocessing modes: {', '.join(preprocessing_modes)}")
    print("Backend status:")
    for status in backend_factory.list_statuses().values():
        selected = " (selected)" if status.engine == backend_result.status.engine else ""
        availability = "available" if status.available else "unavailable"
        print(f"  {status.engine}: {availability}{selected} - {status.message}")

    if not image_paths:
        print("\nNo supplied image path was provided.")
        print("Use --image <path> or a positional image path to run local-image OCR calibration.")
        print("Use --list-targets to see supported OCR read targets.")
        print("Use --preprocess all or --compare-preprocessing to compare OCR preprocessing modes.")
        print("Use --report --workflow buy|sell|all to run a multi-target calibration report.")
        print("Use --compare-ground-truth with --ground-truth <path> to compare OCR output to expected values.")
        return 0

    any_present = False
    reports = []
    ground_truth_reports = []
    for image_path in image_paths:
        label = _display_path(image_path)
        print(f"\nImage: {label}")
        if not image_path.exists():
            print("  status: missing optional supplied image")
            continue
        any_present = True
        if args.report or args.compare_ground_truth:
            try:
                report = report_service.build_report(
                    image_path,
                    workflow=args.workflow,
                    target_ids=targets,
                    preprocessing_modes=preprocessing_modes,
                    backend=backend_result.selected_engine,
                    metadata={"backend": backend_result.to_dict()},
                )
            except SuppliedImageOcrError as exc:
                print(f"  report: ERROR - {exc}")
                continue
            reports.append(report)
            _print_multi_target_report(report)
            if args.compare_ground_truth:
                if not expectations:
                    print("  ground truth: ERROR - no expectations were provided")
                    continue
                comparison = OcrGroundTruthComparisonService(expectations).compare_report(report)
                ground_truth_reports.append(comparison)
                _print_ground_truth_report(comparison)
            continue
        for target in targets:
            if len(preprocessing_modes) > 1:
                _print_compare_results(pipeline, image_path, target, preprocessing_modes)
            else:
                _print_single_result(pipeline, image_path, target, preprocessing_modes[0])

    if not any_present:
        print("\nNo supplied images were present. This is non-blocking for diagnostics.")
    if args.output_json and reports:
        output_path = Path(args.output_json)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(
            json.dumps(
                {
                    "reports": [report.to_dict() for report in reports],
                    "ground_truth_reports": [report.to_dict() for report in ground_truth_reports],
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        print(f"\nWrote calibration report JSON: {_display_path(output_path)}")
    return 0


def _print_targets(registry: OcrReadContractRegistry) -> None:
    print("Supported supplied-image OCR targets:")
    for contract in registry.all():
        print(
            f"  {contract.key}: region={contract.region_id} "
            f"workflow={contract.workflow_type} value_type={contract.value_type}"
        )


def _print_single_result(
    pipeline: SuppliedImageOcrPipeline,
    image_path: Path,
    target: str,
    preprocessing_mode: str,
) -> None:
    try:
        result = pipeline.read_target(image_path, target, preprocessing_mode=preprocessing_mode)
    except SuppliedImageOcrError as exc:
        print(f"  {target}: ERROR - {exc}")
        return
    print(f"  {_format_result_line(result)}")


def _print_compare_results(
    pipeline: SuppliedImageOcrPipeline,
    image_path: Path,
    target: str,
    preprocessing_modes: tuple[str, ...],
) -> None:
    try:
        report = pipeline.compare_preprocessing(
            image_path,
            target,
            preprocessing_modes=preprocessing_modes,
        )
    except SuppliedImageOcrError as exc:
        print(f"  {target}: ERROR - {exc}")
        return
    print(f"  {target}: preprocessing comparison ({len(report.results)} modes)")
    for result in report.results:
        print(f"    {_format_result_line(result)}")


def _print_multi_target_report(report) -> None:  # type: ignore[no-untyped-def]
    status = "READY" if report.success else "REVIEW"
    print(
        f"  report: {status} workflow={report.workflow} backend={report.backend} "
        f"targets={len(report.target_reports)}"
    )
    for target_report in report.target_reports:
        best = target_report.best_candidate
        parsed = f" parsed={best.result.parsed_price}" if best.result.parsed_price is not None else ""
        confidence = f" confidence={best.result.confidence:.3f}" if best.result.confidence is not None else ""
        raw_text = f" raw={best.result.raw_text!r}" if best.result.raw_text else ""
        print(
            f"    {target_report.target_id}: best={best.preprocessing_mode} "
            f"score={best.score} status={'OK' if target_report.success else 'NOT READY'} "
            f"region={target_report.region_id}{parsed}{confidence}{raw_text}"
        )
        if len(target_report.candidates) > 1:
            modes = ", ".join(
                f"{candidate.preprocessing_mode}:{candidate.score}"
                for candidate in sorted(target_report.candidates, key=lambda item: item.rank)
            )
            print(f"      candidates: {modes}")


def _print_ground_truth_report(report) -> None:  # type: ignore[no-untyped-def]
    status = "MATCH" if report.success else "REVIEW"
    print(
        f"  ground truth: {status} workflow={report.workflow} "
        f"targets={len(report.results)}"
    )
    for result in report.results:
        print(
            f"    {result.target_id}: status={result.status} "
            f"success={'yes' if result.success else 'no'} - {result.message}"
        )


def _format_result_line(result) -> str:  # type: ignore[no-untyped-def]
    status = "OK" if result.success else "NOT READY"
    parsed = f" parsed={result.parsed_price}" if result.parsed_price is not None else ""
    confidence = f" confidence={result.confidence:.3f}" if result.confidence is not None else ""
    normalized = f" normalized={result.normalized_text!r}" if result.normalized_text else ""
    preprocessing = result.metadata.get("preprocessing", {})
    mode = preprocessing.get("mode", "unknown") if isinstance(preprocessing, dict) else "unknown"
    return (
        f"{result.target_id}: {status} preprocess={mode} region={result.region_id}"
        f"{parsed}{confidence}{normalized} - {result.message}"
    )


def _load_expectations(
    ground_truth_path: str | None,
    assignments: tuple[str, ...],
):  # type: ignore[no-untyped-def]
    loaded = load_ground_truth_file(ground_truth_path) if ground_truth_path else {}
    inline = {
        expectation.target_id: expectation
        for expectation in (expectation_from_assignment(assignment) for assignment in assignments)
    }
    return merge_expectations(loaded, inline)


def _display_path(path: Path) -> Path | str:
    if not path.is_absolute() or not path.exists():
        return path
    try:
        return path.relative_to(REPO_ROOT)
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
