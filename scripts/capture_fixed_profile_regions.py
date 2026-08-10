from __future__ import annotations

from argparse import ArgumentParser
from datetime import datetime
import json
from pathlib import Path
import re
import sys
from typing import Any


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.capture.image_frame import ImageFrame
from fc_auto.capture.region_capture import RegionCaptureError, RegionCaptureService
from fc_auto.capture.screen_capture_service import ScreenCaptureError, ScreenCaptureService
from fc_auto.window.dpi_awareness import DpiAwarenessService, SUPPORTED_COORDINATE_MODES
from fc_auto.window.fixed_coordinate_profile import FixedClickTarget, FixedCoordinateProfile, FixedCoordinateRegion
from fc_auto.window.game_window import GameWindowError, GameWindowSearchQuery
from fc_auto.window.game_window_finder import GameWindowFinder


DEFAULT_FIXED_PROFILE_PATH = REPO_ROOT / "configs" / "fixed_profiles" / "fc_online_1920x1080_physical.fixed.json"
DEFAULT_OUTPUT_ROOT = REPO_ROOT / "exports" / "diagnostics" / "fixed_profile_validation"
PROTECTED_OUTPUT_DIRS = {"assets", "configs", "src", "tests", "templates"}
DEFAULT_TOLERANCE_PX = 5


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    try:
        profile = FixedCoordinateProfile.load_from_path(args.fixed_profile)
        profile.validate_fixed_client_profile(
            expected_width=profile.reference_client_width,
            expected_height=profile.reference_client_height,
        )
        coordinate_mode = profile.validate_coordinate_mode(args.coordinate_mode)
        targets = resolve_targets(profile, args.targets)
    except GameWindowError as exc:
        print(f"Fixed profile error: {exc}")
        return 1

    print("Fixed Profile Region Capture Diagnostic")
    print("Mode: no clicks, no typing, no paste, no submit, no workflow execution.")
    print(f"Profile: {profile.profile_id}")
    print(f"Coordinate space: {profile.coordinate_space}")
    print(f"Coordinate mode: {coordinate_mode}")
    print("Coordinate scaling: none")
    print(f"Targets: {', '.join(targets)}")

    if args.dry_run_info or not args.output_dir:
        print("\nNo capture was requested.")
        print("Supply --output-dir to explicitly capture the current FC Online client screenshot.")
        print("Manual precondition: put FC Online on the favorite page, BUY modal, or SELL modal yourself.")
        print("This script never clicks, types, pastes, submits, or executes workflow actions.")
        return 0

    try:
        output_dir = build_run_output_dir(Path(args.output_dir))
        report = capture_fixed_profile_regions(
            profile=profile,
            targets=targets,
            title_contains=args.title_contains,
            coordinate_mode=coordinate_mode,
            output_dir=output_dir,
            draw_clicks=args.draw_clicks,
            draw_regions=args.draw_regions,
            save_crops=args.save_crops,
            save_json=args.save_json,
        )
    except (GameWindowError, RegionCaptureError, ScreenCaptureError, OSError, RuntimeError, ValueError) as exc:
        print(f"\nFixed profile capture diagnostic failed: {exc}")
        return 1

    print(f"\nWrote diagnostic output: {display_path(output_dir)}")
    print(f"Full client screenshot: {display_path(Path(report['artifacts']['full_screenshot']))}")
    print(f"Overlay screenshot: {display_path(Path(report['artifacts']['overlay']))}")
    if args.save_crops:
        print(f"Crops directory: {display_path(output_dir / 'crops')}")
    if args.save_json:
        print(f"JSON report: {display_path(output_dir / 'report.json')}")
    return 0


def build_parser() -> ArgumentParser:
    parser = ArgumentParser(description="Capture fixed-profile regions for no-click coordinate diagnostics.")
    parser.add_argument("--dry-run-info", action="store_true", help="Print safety guidance without capture.")
    parser.add_argument("--title-contains", default="FC ONLINE", help="Window title substring to find.")
    parser.add_argument("--fixed-profile", default=str(DEFAULT_FIXED_PROFILE_PATH), help="Fixed profile JSON path.")
    parser.add_argument("--coordinate-mode", choices=SUPPORTED_COORDINATE_MODES, default="physical")
    parser.add_argument("--output-dir", help="Project-local output root for the timestamped diagnostic run.")
    parser.add_argument(
        "--targets",
        help="Optional comma-separated target IDs or groups: favorite,buy,sell,all.",
    )
    parser.add_argument("--draw-clicks", action="store_true", help="Draw stored click crosshairs on the overlay.")
    parser.add_argument("--draw-regions", action="store_true", help="Draw fixed regions and click bboxes on the overlay.")
    parser.add_argument("--save-crops", action="store_true", help="Save individual target crop PNGs.")
    parser.add_argument("--save-json", action="store_true", help="Save JSON coordinate report.")
    return parser


def capture_fixed_profile_regions(
    *,
    profile: FixedCoordinateProfile,
    targets: tuple[str, ...],
    title_contains: str,
    coordinate_mode: str,
    output_dir: Path,
    draw_clicks: bool,
    draw_regions: bool,
    save_crops: bool,
    save_json: bool,
) -> dict[str, Any]:
    dpi_service = DpiAwarenessService()
    dpi_awareness = dpi_service.request_process_awareness()
    finder = GameWindowFinder()
    search = finder.find(GameWindowSearchQuery(title_contains=(title_contains,)))
    if not search.is_found or search.selected is None:
        raise GameWindowError(search.message)
    candidate = search.selected
    if not candidate.visible:
        raise GameWindowError("The selected FC Online window is hidden.")
    if candidate.minimized:
        raise GameWindowError("The selected FC Online window is minimized.")

    diagnostics = dpi_service.inspect_window(
        hwnd=candidate.hwnd,
        client_width=candidate.client_bounds.width,
        client_height=candidate.client_bounds.height,
        origin_x=candidate.client_bounds.origin_x,
        origin_y=candidate.client_bounds.origin_y,
        coordinate_mode=coordinate_mode,
        expected_width=profile.reference_client_width,
        expected_height=profile.reference_client_height,
        tolerance_px=DEFAULT_TOLERANCE_PX,
        physical_capture_compatible=True,
    )
    if not diagnostics.profile_size_matches:
        raise GameWindowError("Current FC Online client size does not match the fixed profile.")
    profile.validate_live_client_size(
        diagnostics.effective_client_size["width"],
        diagnostics.effective_client_size["height"],
        tolerance_px=DEFAULT_TOLERANCE_PX,
    )

    output_dir.mkdir(parents=True, exist_ok=False)
    crop_dir = output_dir / "crops"
    if save_crops:
        crop_dir.mkdir(parents=True, exist_ok=True)

    source_frame = ScreenCaptureService().capture_full_screen()
    monitor_origin = _monitor_origin(source_frame)
    client_screen_region = {
        "name": "fc_online_client",
        "x": diagnostics.effective_client_origin["x"] - monitor_origin["x"],
        "y": diagnostics.effective_client_origin["y"] - monitor_origin["y"],
        "width": profile.reference_client_width,
        "height": profile.reference_client_height,
    }
    region_capture = RegionCaptureService()
    client_frame = region_capture.crop_frame(source_frame, client_screen_region)
    label = screen_label_for_targets(targets)
    full_path = output_dir / f"{label}_full.png"
    overlay_path = output_dir / f"{label}_overlay.png"
    save_frame_png(client_frame, full_path)

    entries = build_target_entries(
        profile=profile,
        targets=targets,
        client_origin=diagnostics.effective_client_origin,
        monitor_origin=monitor_origin,
        client_frame=client_frame,
        crop_dir=crop_dir,
        save_crops=save_crops,
        region_capture=region_capture,
    )
    save_overlay_png(
        client_frame,
        overlay_path,
        entries,
        draw_clicks=draw_clicks,
        draw_regions=draw_regions,
    )

    report = {
        "profile_id": profile.profile_id,
        "coordinate_space": profile.coordinate_space,
        "coordinate_mode": coordinate_mode,
        "coordinate_scaling": "none",
        "client_size": {
            "width": profile.reference_client_width,
            "height": profile.reference_client_height,
        },
        "rectangle_convention": "[x, x + width), [y, y + height)",
        "title_contains": title_contains,
        "window": candidate.to_dict(),
        "dpi_awareness": dpi_awareness.to_dict(),
        "dpi": diagnostics.to_dict(),
        "monitor_origin": monitor_origin,
        "client_screen_region": {
            "x": diagnostics.effective_client_origin["x"],
            "y": diagnostics.effective_client_origin["y"],
            "width": profile.reference_client_width,
            "height": profile.reference_client_height,
        },
        "client_capture_region": {key: client_screen_region[key] for key in ("x", "y", "width", "height")},
        "targets": entries,
        "artifacts": {
            "full_screenshot": str(full_path),
            "overlay": str(overlay_path),
            "crops_dir": str(crop_dir) if save_crops else None,
            "json_report": str(output_dir / "report.json") if save_json else None,
        },
        "safety": {
            "no_clicks": True,
            "no_typing": True,
            "no_paste": True,
            "no_submit": True,
            "workflow_execution": False,
        },
    }
    if save_json:
        (output_dir / "report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def build_target_entries(
    *,
    profile: FixedCoordinateProfile,
    targets: tuple[str, ...],
    client_origin: dict[str, int],
    monitor_origin: dict[str, int],
    client_frame: ImageFrame,
    crop_dir: Path,
    save_crops: bool,
    region_capture: RegionCaptureService,
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    for target_id in targets:
        region = profile.regions.get(target_id)
        click = profile.click_targets.get(target_id)
        entry: dict[str, Any] = {"target_id": target_id}
        if region is not None:
            local_region = _region_dict(region)
            screen_region = _screen_region(local_region, client_origin)
            capture_region = _capture_region(screen_region, monitor_origin)
            crop_path = None
            if save_crops:
                crop = region_capture.crop_frame(client_frame, {"name": target_id, **local_region})
                crop_path = crop_dir / f"{safe_slug(target_id)}.png"
                save_frame_png(crop, crop_path)
            entry["region"] = {
                "local": local_region,
                "screen": screen_region,
                "capture": capture_region,
                "in_client_bounds": _region_inside_client(local_region, client_frame),
                "crop_path": str(crop_path) if crop_path is not None else None,
            }
        if click is not None:
            local_click = {"x": click.center_x, "y": click.center_y}
            screen_click = {
                "x": client_origin["x"] + click.center_x,
                "y": client_origin["y"] + click.center_y,
            }
            capture_click = _capture_point(screen_click, monitor_origin)
            bbox = click.bbox
            entry["click"] = {
                "local": local_click,
                "screen": screen_click,
                "capture": capture_click,
                "bbox": bbox,
                "in_client_bounds": _point_inside_client(local_click, client_frame),
                "inside_declared_bbox_or_region": click_inside_declared_area(click, region),
                "status": click.status,
                "enabled": click.enabled,
                "note": click.note,
            }
        entries.append(entry)
    return entries


def click_inside_declared_area(click: FixedClickTarget, region: FixedCoordinateRegion | None) -> bool:
    if click.bbox is not None:
        bbox = click.bbox
        return (
            bbox["x"] <= click.center_x < bbox["x"] + bbox["width"]
            and bbox["y"] <= click.center_y < bbox["y"] + bbox["height"]
        )
    if region is None:
        return True
    return region.x <= click.center_x < region.right and region.y <= click.center_y < region.bottom


def resolve_targets(profile: FixedCoordinateProfile, raw_targets: str | None) -> tuple[str, ...]:
    if not raw_targets:
        return tuple(dict.fromkeys([*profile.regions.keys(), *profile.click_targets.keys()]))
    resolved: list[str] = []
    for raw in raw_targets.split(","):
        token = raw.strip()
        if not token:
            continue
        if token in {"favorite", "buy", "sell"}:
            prefix = f"{token}."
            resolved.extend(target for target in profile.regions if target.startswith(prefix))
            resolved.extend(target for target in profile.click_targets if target.startswith(prefix))
            continue
        if token == "all":
            resolved.extend([*profile.regions.keys(), *profile.click_targets.keys()])
            continue
        if token not in profile.regions and token not in profile.click_targets:
            raise GameWindowError(f"Unknown fixed-profile target {token!r}.")
        resolved.append(token)
    if not resolved:
        raise GameWindowError("At least one target is required.")
    return tuple(dict.fromkeys(resolved))


def build_run_output_dir(output_root: Path) -> Path:
    root = safe_project_output_root(output_root)
    timestamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    candidate = root / timestamp
    for index in range(1000):
        path = candidate if index == 0 else root / f"{timestamp}_{index:03d}"
        if not path.exists():
            return path
    raise RuntimeError("Could not create a unique diagnostic output directory.")


def safe_project_output_root(path: Path) -> Path:
    resolved = path.expanduser().resolve()
    root = REPO_ROOT.resolve()
    try:
        relative = resolved.relative_to(root)
    except ValueError as exc:
        raise ValueError("Diagnostic output path must be inside the project workspace.") from exc
    if not relative.parts:
        raise ValueError("Diagnostic output path must not be the project root.")
    if relative.parts[0] in PROTECTED_OUTPUT_DIRS:
        raise ValueError("Diagnostic output path must not target assets, configs, src, tests, or templates.")
    return resolved


def save_frame_png(frame: ImageFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image = frame_to_pillow(frame)
    image.save(path)


def save_overlay_png(
    frame: ImageFrame,
    path: Path,
    entries: list[dict[str, Any]],
    *,
    draw_clicks: bool,
    draw_regions: bool,
) -> None:
    image = frame_to_pillow(frame)
    draw_module = __import__("PIL.ImageDraw", fromlist=["ImageDraw"])
    draw = draw_module.Draw(image)
    if draw_regions:
        for entry in entries:
            region = entry.get("region")
            if region is not None:
                local = region["local"]
                _draw_rect(draw, local, color=(32, 180, 255, 255), width=3)
            click = entry.get("click")
            bbox = click.get("bbox") if isinstance(click, dict) else None
            if bbox is not None:
                _draw_rect(draw, bbox, color=(255, 200, 32, 255), width=2)
    if draw_clicks:
        for entry in entries:
            click = entry.get("click")
            if isinstance(click, dict):
                _draw_crosshair(draw, click["local"], color=(255, 48, 48, 255), size=8)
    image.save(path)


def frame_to_pillow(frame: ImageFrame):
    image_module = __import__("PIL.Image", fromlist=["Image"])
    pixel_format = frame.pixel_format.upper()
    if pixel_format == "BGRA":
        return image_module.frombytes("RGBA", (frame.width, frame.height), frame.data, "raw", "BGRA")
    if pixel_format in {"RGBA", "RGB", "L"}:
        return image_module.frombytes(pixel_format, (frame.width, frame.height), frame.data)
    if pixel_format == "BGR":
        return image_module.frombytes("RGB", (frame.width, frame.height), frame.data, "raw", "BGR")
    raise ValueError(f"Unsupported pixel format: {frame.pixel_format}.")


def _draw_rect(draw: Any, region: dict[str, int], *, color: tuple[int, int, int, int], width: int) -> None:
    left = region["x"]
    top = region["y"]
    right = region["x"] + region["width"] - 1
    bottom = region["y"] + region["height"] - 1
    draw.rectangle((left, top, right, bottom), outline=color, width=width)


def _draw_crosshair(draw: Any, point: dict[str, int], *, color: tuple[int, int, int, int], size: int) -> None:
    x = point["x"]
    y = point["y"]
    draw.line((x - size, y, x + size, y), fill=color, width=2)
    draw.line((x, y - size, x, y + size), fill=color, width=2)


def _region_dict(region: FixedCoordinateRegion) -> dict[str, int]:
    return {"x": region.x, "y": region.y, "width": region.width, "height": region.height}


def _screen_region(local: dict[str, int], origin: dict[str, int]) -> dict[str, int]:
    return {
        "x": origin["x"] + local["x"],
        "y": origin["y"] + local["y"],
        "width": local["width"],
        "height": local["height"],
    }


def _capture_region(screen_region: dict[str, int], monitor_origin: dict[str, int]) -> dict[str, int]:
    return {
        "x": screen_region["x"] - monitor_origin["x"],
        "y": screen_region["y"] - monitor_origin["y"],
        "width": screen_region["width"],
        "height": screen_region["height"],
    }


def _capture_point(screen_point: dict[str, int], monitor_origin: dict[str, int]) -> dict[str, int]:
    return {"x": screen_point["x"] - monitor_origin["x"], "y": screen_point["y"] - monitor_origin["y"]}


def _monitor_origin(frame: ImageFrame) -> dict[str, int]:
    monitor = frame.metadata.get("monitor", {}) if isinstance(frame.metadata, dict) else {}
    return {"x": int(monitor.get("left", 0)), "y": int(monitor.get("top", 0))}


def _region_inside_client(region: dict[str, int], frame: ImageFrame) -> bool:
    return (
        region["x"] >= 0
        and region["y"] >= 0
        and region["x"] + region["width"] <= frame.width
        and region["y"] + region["height"] <= frame.height
    )


def _point_inside_client(point: dict[str, int], frame: ImageFrame) -> bool:
    return 0 <= point["x"] < frame.width and 0 <= point["y"] < frame.height


def screen_label_for_targets(targets: tuple[str, ...]) -> str:
    prefixes = {target.split(".", 1)[0] for target in targets if "." in target}
    if len(prefixes) == 1:
        return next(iter(prefixes))
    return "fixed_profile"


def safe_slug(value: str) -> str:
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", value.strip()).strip(".-_") or "target"


def display_path(path: Path) -> str:
    try:
        return str(path.resolve().relative_to(REPO_ROOT.resolve()))
    except ValueError:
        return str(path)


if __name__ == "__main__":
    raise SystemExit(main())
