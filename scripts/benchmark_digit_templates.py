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
    run_digit_template_benchmark,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Benchmark offline fixed-profile digit templates against labeled buy.max_price crops."
    )
    parser.add_argument("--template-dir", required=True, type=Path)
    parser.add_argument("--validation-dir", required=True, type=Path)
    parser.add_argument("--target-id", required=True)
    parser.add_argument("--labels-csv", required=True, type=Path)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--save-debug-failures", type=Path)
    parser.add_argument("--min-score", type=float, default=0.88)
    parser.add_argument("--min-margin", type=float, default=0.06)
    parser.add_argument("--strict-min-score", type=float, default=0.92)
    parser.add_argument("--strict-min-margin", type=float, default=0.08)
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
        report = run_digit_template_benchmark(
            recognizer=recognizer,
            validation_dir=args.validation_dir,
            labels_csv=args.labels_csv,
            save_debug_failures=args.save_debug_failures,
        )
        if args.output_json:
            output_path = resolve_safe_output_path(args.output_json)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_text(
                json.dumps(report.to_dict(), indent=2, sort_keys=True),
                encoding="utf-8",
            )
            output(f"JSON written: {output_path}")
        output("Digit Template Benchmark")
        output(f"total_images={report.total_images}")
        output(f"exact_text_accuracy={report.exact_text_accuracy:.3f}")
        output(f"exact_base_value_accuracy={report.exact_base_value_accuracy:.3f}")
        output(f"false_accept_count={report.false_accept_count}")
        output(f"no_read_count={report.no_read_count}")
        output(f"average_latency_ms={report.average_latency_ms:.3f}")
        if report.false_accept_count:
            output("WARNING: false accepts detected. Review failure_examples in JSON output.")
        return 1 if report.false_accept_count else 0
    except DigitTemplateRecognizerError as exc:
        output(f"ERROR: {exc}")
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
