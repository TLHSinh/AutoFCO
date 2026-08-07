from __future__ import annotations

import unittest

from fc_auto.workflow.max_price_confidence import (
    CONFIDENCE_ALGORITHM_VERSION,
    MaxPriceCompositeConfidence,
)


LAST_20400 = 20_400_000_000_000
PRICE_21700 = 21_700_000_000_000
PRICE_2400 = 2_400_000_000_000


def candidate(
    raw: str,
    *,
    confidence: float | None,
    parse_status: str = "parsed",
    parsed_type: str = "price_b_suffix",
    parse_source: str = "direct",
    base_value: int | None = None,
    config_id: str = "price_b_suffix_psm7",
    preprocess_mode: str = "none",
) -> dict[str, object]:
    parsed_values: dict[str, object] = {}
    if base_value is not None:
        parsed_values["price_base_value"] = base_value
        parsed_values["price_b_value"] = base_value // 1_000_000_000
    return {
        "target_id": "buy.max_price",
        "preprocess_mode": preprocess_mode,
        "tesseract_config_id": config_id,
        "raw_text": raw,
        "cleaned_text": raw,
        "confidence": confidence,
        "parse_status": parse_status,
        "parsed_type": parsed_type,
        "parsed_values": parsed_values,
        "parse_source": parse_source,
    }


class MaxPriceCompositeConfidenceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.calculator = MaxPriceCompositeConfidence()

    def test_zero_raw_confidence_with_candidate_agreement_becomes_trusted(self) -> None:
        selected = candidate("21,700B", confidence=0.0, base_value=PRICE_21700)
        candidates = [
            selected,
            candidate("21,700B", confidence=0.0, base_value=PRICE_21700, config_id="price_b_suffix_psm6"),
            candidate("21,7008", confidence=0.41, parse_status="parse_failed", parsed_type="unknown", config_id="price_b_suffix_psm8"),
            candidate("21,7008", confidence=0.41, parse_status="parse_failed", parsed_type="unknown", config_id="price_b_suffix_psm13"),
        ]
        result = self.calculator.compute(
            selected=selected,
            candidates=tuple(candidates),
            last_price_base_value=LAST_20400,
        )
        self.assertGreater(result.effective_confidence, 0.50)
        self.assertEqual(result.selected_digit_key, "21700")
        self.assertEqual(result.candidate_digit_key_counts["21700"], 4)
        self.assertEqual(result.parsed_price_counts[str(PRICE_21700)], 2)
        self.assertEqual(result.suffix_conflict_penalty, 0.0)
        self.assertAlmostEqual(result.ratio_vs_last or 0.0, PRICE_21700 / LAST_20400, places=3)
        self.assertEqual(result.confidence_algorithm_version, CONFIDENCE_ALGORITHM_VERSION)

    def test_b_and_eight_suffix_confusion_is_not_a_hard_conflict(self) -> None:
        selected = candidate("21,700B", confidence=0.0, base_value=PRICE_21700)
        eight = candidate("21,7008", confidence=0.41, parse_status="parse_failed", parsed_type="unknown")
        result = self.calculator.compute(
            selected=selected,
            candidates=(selected, eight),
            last_price_base_value=LAST_20400,
        )
        self.assertEqual(result.suffix_conflict_penalty, 0.0)
        self.assertEqual(result.candidate_digit_key_counts["21700"], 2)

    def test_implausible_ratio_keeps_false_reset_low_confidence(self) -> None:
        selected = candidate("2,400B", confidence=0.0, base_value=PRICE_2400)
        result = self.calculator.compute(
            selected=selected,
            candidates=(selected,),
            last_price_base_value=LAST_20400,
        )
        self.assertLessEqual(result.effective_confidence, 0.50)
        self.assertEqual(result.ratio_penalty, -0.50)

    def test_different_high_confidence_digit_key_lowers_confidence(self) -> None:
        selected = candidate("21,700B", confidence=0.20, base_value=PRICE_21700)
        conflict = candidate("20,700B", confidence=0.90, base_value=20_700_000_000_000)
        result = self.calculator.compute(
            selected=selected,
            candidates=(selected, conflict),
            last_price_base_value=LAST_20400,
        )
        self.assertLess(result.price_conflict_penalty, 0.0)

    def test_malformed_grouping_lowers_confidence(self) -> None:
        selected = candidate("21700B", confidence=0.30, base_value=PRICE_21700)
        result = self.calculator.compute(
            selected=selected,
            candidates=(selected,),
            last_price_base_value=LAST_20400,
        )
        self.assertEqual(result.malformed_penalty, -0.30)

    def test_effective_confidence_is_clamped(self) -> None:
        selected = candidate("21,700B", confidence=1.0, base_value=PRICE_21700)
        result = self.calculator.compute(
            selected=selected,
            candidates=(selected, selected, selected),
            last_price_base_value=LAST_20400,
        )
        self.assertEqual(result.effective_confidence, 1.0)


if __name__ == "__main__":
    unittest.main()
