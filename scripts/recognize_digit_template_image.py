from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Sequence


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.ocr.digit_template_models import DigitTemplateThresholds
from fc_auto.ocr.digit_template_recognizer import (
    DigitTemplateRecognizer,
    DigitTemplateRecognizerError,
    resolve_safe_output_path,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Recognize one fixed-profile buy.max_price crop using offline digit templates."
    )
    parser.add_argument("--template-dir", required=True, type=Path)
    parser.add_argument("--target-id", required=True)
    parser.add_argument("--image", required=True, type=Path)
    parser.add_argument("--min-score", type=float, default=0.88)
    parser.add_argument("--min-margin", type=float, default=0.06)
    parser.add_argument("--strict-min-score", type=float, default=0.92)
    parser.add_argument("--strict-min-margin", type=float, default=0.08)
    parser.add_argument("--save-debug", type=Path)
    parser.add_argument("--output-json", type=Path)
    return parser


def main(argv: Sequence[str] | None = None, *, output=print) -> int:
    args = build_parser().parse_args(argv)
    try:
        thresholds = DigitTemplateThresholds(
            min_score=args.min_score,
            min_margin=args.min_margin,
            strict_min_score=args.strict_min_score,
            strict_min_margin=args.strict_min_margin,
        )
        recognizer = DigitTemplateRecognizer(
            template_dir=args.template_dir,
            target_id=args.target_id,
            thresholds=thresholds,
        )
        result = recognizer.recognize_image(args.image, save_debug=args.save_debug)
        if args.output_json:
            output_path = resolve_safe_output_path(args.output_json)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(
                json.dumps(result.to_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
            output(f"JSON written: {output_path}")
        status = "VALID" if result.valid else "INVALID"
        output(
            f"{status} {result.target_id}: text={result.recognized_text!r} "
            f"base={result.normalized_base_value} confidence={result.confidence:.3f} "
            f"failure={result.failure_reason or 'none'}"
        )
        return 0 if result.valid else 1
    except DigitTemplateRecognizerError as exc:
        output(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
