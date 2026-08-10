from __future__ import annotations

import argparse
from copy import deepcopy
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import sys
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from fc_auto.window.fixed_coordinate_profile import FixedCoordinateProfile
from fc_auto.window.game_window import GameWindowError


TARGET_PROFILE_ID = "fc_online_1600x900_physical_laptop_scale125_derived"
PIXEL_REGION_FIELDS = {"x", "y", "width", "height", "row_height"}
PIXEL_CLICK_FIELDS = {"click_x", "click_y", "center_x", "center_y", "bbox_x", "bbox_y", "bbox_width", "bbox_height"}
PIXEL_TABLE_FIELDS = {"x", "y", "width", "height", "header_height", "data_start_y", "row_height"}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "Generate a derived fixed profile by offline scaling an already validated fixed profile. "
            "Rounding uses Decimal ROUND_HALF_UP; runtime coordinate scaling remains disabled."
        )
    )
    parser.add_argument("--source-profile", type=Path, required=True)
    parser.add_argument("--target-client-width", type=int, required=True)
    parser.add_argument("--target-client-height", type=int, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        generated = generate_scaled_profile(
            source_profile=args.source_profile,
            target_client_width=args.target_client_width,
            target_client_height=args.target_client_height,
        )
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(generated, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
        print(f"Generated derived fixed profile: {args.output}")
        print("Rounding: Decimal ROUND_HALF_UP; runtime coordinate scaling remains disabled.")
        return 0
    except (ValueError, GameWindowError) as exc:
        print(f"NOT_READY: {exc}")
        return 2


def generate_scaled_profile(
    *,
    source_profile: Path | str,
    target_client_width: int,
    target_client_height: int,
) -> dict[str, Any]:
    source_path = Path(source_profile)
    if target_client_width <= 0 or target_client_height <= 0:
        raise ValueError("Target client width and height must be positive.")
    data = json.loads(source_path.read_text(encoding="utf-8"))
    source_width = int(data["client_width"])
    source_height = int(data["client_height"])
    scale_x = Decimal(target_client_width) / Decimal(source_width)
    scale_y = Decimal(target_client_height) / Decimal(source_height)

    result = deepcopy(data)
    result["profile_id"] = TARGET_PROFILE_ID
    result["client_width"] = int(target_client_width)
    result["client_height"] = int(target_client_height)

    for region in result.get("regions", {}).values():
        _scale_mapping_fields(region, PIXEL_REGION_FIELDS, scale_x=scale_x, scale_y=scale_y)
    for target in result.get("click_targets", {}).values():
        _scale_mapping_fields(target, PIXEL_CLICK_FIELDS, scale_x=scale_x, scale_y=scale_y)
    for contract in result.get("table_contracts", {}).values():
        _scale_table_contract(contract, scale_x=scale_x, scale_y=scale_y)

    notes = list(result.get("notes", []))
    notes.append(
        "This 1600x900 profile is offline-derived from the validated 1920x1080 physical profile; "
        "runtime coordinate scaling is not allowed."
    )
    result["notes"] = notes
    result["metadata"] = {
        **dict(result.get("metadata", {})),
        "coordinate_mode": "physical",
        "coordinate_scaling": "offline_derived_not_runtime",
        "status": "unvalidated",
        "derived_from": source_path.as_posix(),
        "source_client_width": source_width,
        "source_client_height": source_height,
        "target_client_width": int(target_client_width),
        "target_client_height": int(target_client_height),
        "scale_x": float(scale_x),
        "scale_y": float(scale_y),
        "requires_capture_validation": True,
        "requires_ocr_template_validation": True,
        "runtime_scaling_allowed": False,
        "rounding": "ROUND_HALF_UP",
    }

    _validate_scaled_profile(result)
    return result


def _scale_mapping_fields(mapping: dict[str, Any], field_names: set[str], *, scale_x: Decimal, scale_y: Decimal) -> None:
    for key in tuple(mapping.keys()):
        if key not in field_names or mapping[key] is None:
            continue
        if not isinstance(mapping[key], int) or isinstance(mapping[key], bool):
            raise ValueError(f"Pixel field {key} must be an integer before scaling.")
        scale = scale_y if key in {"y", "height", "click_y", "center_y", "bbox_y", "bbox_height", "row_height"} else scale_x
        scaled = _round_half_up(int(mapping[key]), scale)
        if key in {"width", "height", "bbox_width", "bbox_height", "row_height"}:
            scaled = max(1, scaled)
        mapping[key] = scaled


def _scale_table_contract(contract: dict[str, Any], *, scale_x: Decimal, scale_y: Decimal) -> None:
    for key in ("price_column", "quantity_column"):
        column = contract.get(key)
        if isinstance(column, dict):
            _scale_mapping_fields(column, {"x", "width"}, scale_x=scale_x, scale_y=scale_y)
    _scale_mapping_fields(contract, PIXEL_TABLE_FIELDS, scale_x=scale_x, scale_y=scale_y)


def _round_half_up(value: int, scale: Decimal) -> int:
    return int((Decimal(value) * scale).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _validate_scaled_profile(data: dict[str, Any]) -> None:
    profile = FixedCoordinateProfile.from_dict(data)
    width = profile.reference_client_width
    height = profile.reference_client_height
    for target_id, region in profile.regions.items():
        if region.x < 0 or region.y < 0 or region.right > width or region.bottom > height:
            raise ValueError(f"Scaled region {target_id} is outside {width}x{height}.")
    for target_id, target in profile.click_targets.items():
        if not (0 <= target.center_x < width and 0 <= target.center_y < height):
            raise ValueError(f"Scaled click target {target_id} is outside {width}x{height}.")
        if target.bbox is not None:
            bbox = target.bbox
            inside = (
                bbox["x"] <= target.center_x < bbox["x"] + bbox["width"]
                and bbox["y"] <= target.center_y < bbox["y"] + bbox["height"]
            )
            if not inside:
                raise ValueError(f"Scaled click target {target_id} is outside its declared bbox.")
        elif target_id in profile.regions:
            region = profile.regions[target_id]
            inside = region.x <= target.center_x < region.right and region.y <= target.center_y < region.bottom
            if not inside:
                raise ValueError(f"Scaled click target {target_id} is outside its row/region.")


if __name__ == "__main__":
    raise SystemExit(main())
