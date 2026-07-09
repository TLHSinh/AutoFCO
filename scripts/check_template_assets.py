from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.assets.template_asset_inventory import TemplateAssetInventory, TemplateInventoryReport


SEMANTIC_TEMPLATE_NOTE = (
    "Identical-looking semantic button templates are allowed; matching must use "
    "the expected filename plus region/window context."
)


def render_report(report: TemplateInventoryReport) -> list[str]:
    missing_required = report.missing_required()
    optional_future = tuple(
        item for item in report.templates if not item.required and item.group == "popup" and item.status != "present"
    )
    lines = [
        "Template Asset Readiness",
        f"Base directory: {report.base_dir}",
        f"Readiness: {'READY' if report.ready else 'BLOCKED'}",
        f"Status: {report.status}",
        report.message,
        "",
        "Missing or invalid required core templates:",
    ]
    if missing_required:
        lines.extend(f"- {item.filename}: {item.status} ({item.message})" for item in missing_required)
    else:
        lines.append("- none")

    lines.append("")
    lines.append("Optional/future popup templates that are missing or invalid:")
    if optional_future:
        lines.extend(f"- {item.filename}: {item.status} ({item.message})" for item in optional_future)
    else:
        lines.append("- none")

    lines.append("")
    lines.append("Unexpected files:")
    if report.unexpected_files:
        lines.extend(f"- {filename}" for filename in report.unexpected_files)
    else:
        lines.append("- none")

    lines.append("")
    lines.append(f"Note: {SEMANTIC_TEMPLATE_NOTE}")
    return lines


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Check clean template asset readiness in read-only mode.")
    parser.add_argument(
        "--base-dir",
        default="assets/templates/fc_online",
        help="Template asset directory to inspect. Defaults to assets/templates/fc_online.",
    )
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    report = TemplateAssetInventory(base_dir=args.base_dir).inspect()
    for line in render_report(report):
        print(line)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
