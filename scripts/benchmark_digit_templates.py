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
    run_digit_template_threshold_sweep,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Benchmark offline fixed-profile digit templates against labeled price crops."
    )
    parser.add_argument("--template-dir", required=True, type=Path)
    parser.add_argument("--validation-dir", required=True, type=Path)
    parser.add_argument("--target-id", required=True)
    parser.add_argument(
        "--template-target-id",
        help="Template-library target to reuse. Defaults to --target-id.",
    )
    parser.add_argument(
        "--labels-target-id",
        help="Target stored in labels.csv. Defaults to --target-id.",
    )
    parser.add_argument("--labels-csv", required=True, type=Path)
    parser.add_argument("--output-json", type=Path)
    parser.add_argument("--save-debug-failures", type=Path)
    parser.add_argument("--min-score", type=float, default=0.88)
    parser.add_argument("--min-confidence", type=float)
    parser.add_argument("--min-margin", type=float, default=0.06)
    parser.add_argument("--strict-min-score", type=float, default=0.92)
    parser.add_argument("--strict-min-margin", type=float, default=0.08)
    parser.add_argument("--confidence-threshold-sweep")
    return parser


def main(argv: Sequence[str] | None = None, *, output=print) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.min_confidence is not None and (args.min_confidence < 0.50 or args.min_confidence > 1.00):
            raise DigitTemplateRecognizerError("--min-confidence must be between 0.50 and 1.00.")
        min_score = args.min_confidence if args.min_confidence is not None else args.min_score
        strict_min_score = args.min_confidence if args.min_confidence is not None else args.strict_min_score
        min_margin = 0.0 if args.min_confidence is not None else args.min_margin
        strict_min_margin = 0.0 if args.min_confidence is not None else args.strict_min_margin
        thresholds = DigitTemplateThresholds(
            min_score=min_score,
            min_margin=min_margin,
            strict_min_score=strict_min_score,
            strict_min_margin=strict_min_margin,
        )
        template_target_id = args.template_target_id or args.target_id
        labels_target_id = args.labels_target_id or args.target_id
        sweep_payload: list[dict[str, object]] | None = None
        if args.confidence_threshold_sweep:
            sweep_values = _parse_threshold_sweep(args.confidence_threshold_sweep)
            sweep = run_digit_template_threshold_sweep(
                template_dir=args.template_dir,
                target_id=template_target_id,
                validation_dir=args.validation_dir,
                labels_csv=args.labels_csv,
                thresholds=sweep_values,
                labels_target_id=labels_target_id,
                min_margin=0.0,
                strict_min_margin=0.0,
            )
            sweep_payload = [summary.to_dict() for summary in sweep]
        recognizer = DigitTemplateRecognizer(
            template_dir=args.template_dir,
            target_id=template_target_id,
            thresholds=thresholds,
        )
        report = run_digit_template_benchmark(
            recognizer=recognizer,
            validation_dir=args.validation_dir,
            labels_csv=args.labels_csv,
            labels_target_id=labels_target_id,
            save_debug_failures=args.save_debug_failures,
        )
        if args.output_json:
            output_path = resolve_safe_output_path(args.output_json)
            output_path.parent.mkdir(parents=True, exist_ok=True)
            payload = report.to_dict()
            payload["target_id"] = args.target_id
            payload["template_target_id"] = template_target_id
            payload["labels_target_id"] = labels_target_id
            payload["shared_template_library"] = template_target_id != args.target_id
            if args.min_confidence is not None:
                payload["min_confidence"] = args.min_confidence
            if sweep_payload is not None:
                payload["confidence_threshold_sweep"] = sweep_payload
            output_path.write_text(
                json.dumps(payload, indent=2, sort_keys=True),
                encoding="utf-8",
            )
            output(f"JSON written: {output_path}")
        output("Digit Template Benchmark")
        output(f"target_id={args.target_id}")
        output(f"template_target_id={template_target_id}")
        output(f"labels_target_id={labels_target_id}")
        output(f"total_images={report.total_images}")
        output(f"exact_text_accuracy={report.exact_text_accuracy:.3f}")
        output(f"exact_base_value_accuracy={report.exact_base_value_accuracy:.3f}")
        output(f"false_accept_count={report.false_accept_count}")
        output(f"no_read_count={report.no_read_count}")
        output(f"average_latency_ms={report.average_latency_ms:.3f}")
        if report.false_accept_count:
            output("WARNING: false accepts detected. Review failure_examples in JSON output.")
        if sweep_payload is not None:
            output("Confidence Threshold Sweep")
            for row in sweep_payload:
                output(
                    "threshold={threshold:.2f} accepted={accepted_count} "
                    "false_accept_count={false_accept_count} no_read_count={no_read_count} "
                    "exact_base_value_accuracy={exact_base_value_accuracy:.3f}".format(**row)
                )
        return 1 if report.false_accept_count else 0
    except DigitTemplateRecognizerError as exc:
        output(f"ERROR: {exc}")
        return 2


def _parse_threshold_sweep(value: str) -> tuple[float, ...]:
    thresholds: list[float] = []
    for raw in value.split(","):
        raw = raw.strip()
        if not raw:
            continue
        try:
            threshold = float(raw)
        except ValueError as exc:
            raise DigitTemplateRecognizerError("--confidence-threshold-sweep must contain comma-separated numbers.") from exc
        if threshold < 0.50 or threshold > 1.00:
            raise DigitTemplateRecognizerError("--confidence-threshold-sweep values must be between 0.50 and 1.00.")
        thresholds.append(threshold)
    if not thresholds:
        raise DigitTemplateRecognizerError("--confidence-threshold-sweep must include at least one threshold.")
    return tuple(thresholds)


if __name__ == "__main__":
    raise SystemExit(main())
