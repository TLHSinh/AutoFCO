from __future__ import annotations

from argparse import ArgumentParser
from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.domain.errors import SuppliedImageOcrError
from fc_auto.ocr.supplied_image_ocr import SuppliedImageOcrPipeline


DEFAULT_IMAGES = (
    REPO_ROOT / "assets" / "screenshots" / "reference" / "buy_player_window.png",
    REPO_ROOT / "assets" / "screenshots" / "reference" / "sell_player_window.png",
    REPO_ROOT / "assets" / "screenshots" / "annotated" / "buy_player_window_annotated.png",
    REPO_ROOT / "assets" / "screenshots" / "annotated" / "sell_player_window_annotated.png",
)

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
    parser.add_argument("--target", action="append", dest="targets", help="OCR contract target to read.")
    args = parser.parse_args(argv)

    image_paths = tuple(Path(path) for path in args.images) if args.images else DEFAULT_IMAGES
    targets = tuple(args.targets) if args.targets else DEFAULT_TARGETS
    pipeline = SuppliedImageOcrPipeline()

    print("Supplied-Image OCR Calibration Diagnostic")
    print("Mode: supplied/local images only; no screen capture, clicks, keyboard input, or workflow execution.")
    print("OCR service: not configured by default; inject/configure OCR to perform real recognition.")

    any_present = False
    for image_path in image_paths:
        label = image_path.relative_to(REPO_ROOT) if image_path.is_absolute() and image_path.exists() else image_path
        print(f"\nImage: {label}")
        if not image_path.exists():
            print("  status: missing optional supplied image")
            continue
        any_present = True
        for target in targets:
            try:
                result = pipeline.read_target(image_path, target)
            except SuppliedImageOcrError as exc:
                print(f"  {target}: ERROR - {exc}")
                continue
            status = "OK" if result.success else "NOT READY"
            parsed = f" parsed={result.parsed_price}" if result.parsed_price is not None else ""
            print(f"  {target}: {status} region={result.region_id}{parsed} - {result.message}")

    if not any_present:
        print("\nNo optional supplied screenshots were present. This is non-blocking for tests.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
