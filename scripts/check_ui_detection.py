from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.assets.template_asset_inventory import TemplateAssetInventory
from fc_auto.domain.errors import UIDetectorError
from fc_auto.safety.region_config_loader import RegionConfigLoader
from fc_auto.vision.template_matcher import TemplateMatcher
from fc_auto.vision.ui_detection_alignment import (
    UiDetectionAlignmentReport,
    UiDetectionAlignmentChecker,
)
from fc_auto.vision.ui_detection_budget import (
    UiDetectionBudgetReport,
    UiDetectionBudgetChecker,
)
from fc_auto.vision.ui_detection_roi import (
    UiDetectionRoiReport,
    UiDetectionRoiChecker,
)
from fc_auto.vision.ui_detector import UIDetector


ANNOTATED_DIAGNOSTIC_NOTE = (
    "Annotated screenshot matching is diagnostic only; labels, borders, and overlays can interfere."
)


@dataclass(frozen=True, slots=True)
class ScreenshotDiagnosticSpec:
    kind: str
    filename: str
    targets: tuple[str, ...]
    note: str


REFERENCE_DIAGNOSTICS: tuple[ScreenshotDiagnosticSpec, ...] = (
    ScreenshotDiagnosticSpec(
        kind="reference",
        filename="favorite_players_page.png",
        targets=("favorite_page", "buy_open_button", "sell_open_button"),
        note="Clean reference screenshot diagnostic.",
    ),
    ScreenshotDiagnosticSpec(
        kind="reference",
        filename="buy_player_window.png",
        targets=("buy_window", "buy_confirm_button", "buy_cancel_button"),
        note="Clean BUY window reference diagnostic.",
    ),
    ScreenshotDiagnosticSpec(
        kind="reference",
        filename="sell_player_window.png",
        targets=("sell_window", "sell_confirm_button", "sell_cancel_button"),
        note="Clean SELL window reference diagnostic.",
    ),
)

ANNOTATED_DIAGNOSTICS: tuple[ScreenshotDiagnosticSpec, ...] = (
    ScreenshotDiagnosticSpec(
        kind="annotated",
        filename="favorite_players_page_annotated.png",
        targets=("favorite_page", "buy_open_button", "sell_open_button"),
        note=ANNOTATED_DIAGNOSTIC_NOTE,
    ),
    ScreenshotDiagnosticSpec(
        kind="annotated",
        filename="buy_player_window_annotated.png",
        targets=("buy_window", "buy_confirm_button", "buy_cancel_button"),
        note=ANNOTATED_DIAGNOSTIC_NOTE,
    ),
    ScreenshotDiagnosticSpec(
        kind="annotated",
        filename="sell_player_window_annotated.png",
        targets=("sell_window", "sell_confirm_button", "sell_cancel_button"),
        note=ANNOTATED_DIAGNOSTIC_NOTE,
    ),
)


def run_diagnostics(
    *,
    template_dir: Path,
    region_config: Path,
    reference_dir: Path,
    annotated_dir: Path,
    threshold: float,
    max_search_positions: int = 50_000,
) -> tuple[list[str], bool]:
    inventory_report = TemplateAssetInventory(base_dir=template_dir).inspect()
    lines = [
        "Offline UI Detection Smoke Diagnostic",
        f"Template directory: {template_dir}",
        f"Region config: {region_config}",
        f"Template readiness: {'READY' if inventory_report.ready else 'BLOCKED'}",
        inventory_report.message,
        "",
        f"Note: {ANNOTATED_DIAGNOSTIC_NOTE}",
    ]
    if not inventory_report.ready:
        lines.append("Skipping UI detection because required core templates are missing or invalid.")
        return lines, False

    region_guard = RegionConfigLoader().load_guard_from_path(region_config)
    alignment_report = UiDetectionAlignmentChecker(
        template_base_dir=template_dir,
        diagnostic_budget=max_search_positions,
    ).check(region_guard)
    lines.extend(_render_alignment_report(alignment_report))
    budget_report = UiDetectionBudgetChecker(
        template_base_dir=template_dir,
        budget_limit=max_search_positions,
        skip_over_budget=True,
    ).check(region_guard, alignment_report=alignment_report)
    lines.extend(_render_budget_report(budget_report))
    roi_report = UiDetectionRoiChecker(
        template_base_dir=template_dir,
        budget_limit=max_search_positions,
    ).check(
        region_guard,
        alignment_report=alignment_report,
        budget_report=budget_report,
    )
    lines.extend(_render_roi_report(roi_report))

    detector = UIDetector(
        matcher=TemplateMatcher(template_base_dir=template_dir, default_threshold=threshold)
    )
    lines.extend(_render_specs(
        detector=detector,
        region_guard=region_guard,
        base_dir=reference_dir,
        specs=REFERENCE_DIAGNOSTICS,
        threshold=threshold,
        budget_report=budget_report,
    ))
    lines.extend(_render_specs(
        detector=detector,
        region_guard=region_guard,
        base_dir=annotated_dir,
        specs=ANNOTATED_DIAGNOSTICS,
        threshold=threshold,
        budget_report=budget_report,
    ))
    return lines, True


def _render_alignment_report(report: UiDetectionAlignmentReport) -> list[str]:
    lines = [
        "",
        "Region/Template Alignment:",
        f"  status: {'READY' if report.ready_for_diagnostics else 'REVIEW REQUIRED'}",
    ]
    for status, count in sorted(report.status_counts().items()):
        lines.append(f"  {status}: {count}")
    for result in report.results:
        recommended = result.recommended_region_id or "-"
        dimensions = (
            f"{result.template_width}x{result.template_height}"
            if result.template_width is not None and result.template_height is not None
            else "unknown"
        )
        budget_note = " exceeds-budget" if result.exceeds_diagnostic_budget else ""
        lines.append(
            "  "
            f"{result.target_id}/{result.template_filename}: "
            f"{result.status} template={dimensions} primary={result.primary_region_id} "
            f"recommended={recommended}{budget_note} - {result.message}"
        )
    return lines


def _render_budget_report(report: UiDetectionBudgetReport) -> list[str]:
    lines = [
        "",
        "Search Budget Review:",
        f"  budget limit: {report.budget_limit}",
    ]
    for status, count in sorted(report.status_counts().items()):
        lines.append(f"  {status}: {count}")
    for result in report.results:
        region = result.selected_region_id or "-"
        template_dimensions = (
            f"{result.template_width}x{result.template_height}"
            if result.template_width is not None and result.template_height is not None
            else "unknown"
        )
        region_dimensions = (
            f"{result.selected_region_width}x{result.selected_region_height}"
            if result.selected_region_width is not None and result.selected_region_height is not None
            else "unknown"
        )
        cost = result.estimated_cost if result.estimated_cost is not None else "unknown"
        skip_note = " skip" if result.should_skip else ""
        lines.append(
            "  "
            f"{result.target_id}/{result.template_filename}: "
            f"{result.budget_status}{skip_note} template={template_dimensions} "
            f"region={region} region_size={region_dimensions} "
            f"cost={cost}/{result.budget_limit} - {result.recommendation}"
        )
    return lines


def _render_roi_report(report: UiDetectionRoiReport) -> list[str]:
    lines = [
        "",
        "ROI Strategy Review:",
        f"  automation ready: {'YES' if report.automation_ready else 'NO'}",
    ]
    for status, count in sorted(report.status_counts().items()):
        lines.append(f"  {status}: {count}")
    for result in report.results:
        selected = result.selected_region_id or "-"
        fallback = result.fallback_region_id or "-"
        readiness = "ready" if result.automation_ready else "not-ready"
        expanded = _expanded_roi_text(result)
        lines.append(
            "  "
            f"{result.target_id}/{result.template_filename}: "
            f"{result.roi_status} {readiness} primary={result.primary_region_id} "
            f"selected={selected} fallback={fallback} "
            f"alignment={result.alignment_status} budget={result.budget_status} "
            f"{expanded}- "
            f"{result.recommendation}"
        )
    return lines


def _expanded_roi_text(result) -> str:
    expanded = result.expanded_roi
    if expanded is None:
        return ""
    parent = expanded.parent_region_id or "-"
    cost = expanded.estimated_cost if expanded.estimated_cost is not None else "n/a"
    fit = "fits" if expanded.template_fits else "no-fit"
    clamp = "clamped" if expanded.parent_clamped else "local"
    return (
        f"expanded={expanded.width}x{expanded.height} "
        f"parent={parent} {clamp} {fit} cost={cost} "
    )


def _render_specs(
    *,
    detector: UIDetector,
    region_guard,
    base_dir: Path,
    specs: tuple[ScreenshotDiagnosticSpec, ...],
    threshold: float,
    budget_report: UiDetectionBudgetReport,
) -> list[str]:
    lines: list[str] = ["", f"{specs[0].kind.title()} screenshots: {base_dir}"]
    for spec in specs:
        image_path = base_dir / spec.filename
        lines.append(f"- {spec.filename}: {spec.note}")
        if not image_path.exists():
            lines.append("  status: missing optional supplied screenshot")
            continue
        if image_path.stat().st_size <= 0:
            lines.append("  status: empty optional supplied screenshot")
            continue
        for target_id in spec.targets:
            lines.append(_render_target_detection(
                detector=detector,
                region_guard=region_guard,
                image_path=image_path,
                target_id=target_id,
                threshold=threshold,
                budget_report=budget_report,
            ))
    return lines


def _render_target_detection(
    *,
    detector: UIDetector,
    region_guard,
    image_path: Path,
    target_id: str,
    threshold: float,
    budget_report: UiDetectionBudgetReport,
) -> str:
    budget_result = _budget_result_for_target(budget_report, target_id)
    if budget_result is not None and budget_result.should_skip:
        return (
            f"  {target_id}: SKIPPED "
            f"(budget status {budget_result.budget_status}; estimated cost "
            f"{budget_result.estimated_cost} exceeds diagnostic budget "
            f"{budget_result.budget_limit})"
        )
    try:
        result = detector.detect(target_id, image_path, region_guard, threshold=threshold)
    except UIDetectorError as exc:
        return f"  {target_id}: ERROR ({exc})"
    status = "MATCHED" if result.matched else "NOT DETECTED"
    score = f"{result.score:.6f}" if result.score is not None else "n/a"
    return (
        f"  {target_id}: {status} "
        f"score={score} template={result.template_name} region={result.region_id}"
    )


def _budget_result_for_target(report: UiDetectionBudgetReport, target_id: str):
    candidates = tuple(result for result in report.results if result.target_id == target_id)
    if not candidates:
        return None
    return min(
        candidates,
        key=lambda result: result.estimated_cost
        if result.estimated_cost is not None else result.budget_limit + 1,
    )


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run offline supplied-image UI detection diagnostics.")
    parser.add_argument(
        "--template-dir",
        default="assets/templates/fc_online",
        help="Clean template asset directory. Defaults to assets/templates/fc_online.",
    )
    parser.add_argument(
        "--region-config",
        default="configs/regions/fc_online_regions.example.yaml",
        help="Read-only region config path.",
    )
    parser.add_argument(
        "--reference-dir",
        default="assets/screenshots/reference",
        help="Reference screenshot directory.",
    )
    parser.add_argument(
        "--annotated-dir",
        default="assets/screenshots/annotated",
        help="Annotated screenshot directory.",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.95,
        help="Template match threshold. Defaults to 0.95.",
    )
    parser.add_argument(
        "--max-search-positions",
        type=int,
        default=50_000,
        help="Maximum estimated search positions per target before a diagnostic is skipped.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    lines, ready = run_diagnostics(
        template_dir=Path(args.template_dir),
        region_config=Path(args.region_config),
        reference_dir=Path(args.reference_dir),
        annotated_dir=Path(args.annotated_dir),
        threshold=args.threshold,
        max_search_positions=args.max_search_positions,
    )
    for line in lines:
        print(line)
    return 0 if ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
