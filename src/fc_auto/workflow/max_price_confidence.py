from __future__ import annotations

from collections import Counter
from copy import deepcopy
from dataclasses import dataclass, field
import re
from typing import Any


CONFIDENCE_ALGORITHM_VERSION = "composite_v1"
_STRICT_B_SUFFIX_PRICE_PATTERN = re.compile(r"^\d{1,3}(?:,\d{3})*B$")
_MALFORMED_GROUPING_PATTERN = re.compile(r"^\d{4,}B$|^\d{1,3}(?:,\d{1,2}|\d{4,})(?:,\d+)*B$")


@dataclass(frozen=True, slots=True)
class NormalizedMaxPriceCandidate:
    raw_text: str
    cleaned_text: str
    confidence: float | None
    parse_status: str
    parse_source: str
    parsed_type: str
    parsed_price_base_value: int | None
    digit_key: str
    suffix_class: str
    tesseract_config_id: str | None
    preprocess_mode: str | None

    @property
    def parsed(self) -> bool:
        return self.parse_status == "parsed" and self.parsed_price_base_value is not None

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_text": self.raw_text,
            "cleaned_text": self.cleaned_text,
            "confidence": self.confidence,
            "parse_status": self.parse_status,
            "parse_source": self.parse_source,
            "parsed_type": self.parsed_type,
            "parsed_price_base_value": self.parsed_price_base_value,
            "digit_key": self.digit_key,
            "suffix_class": self.suffix_class,
            "tesseract_config_id": self.tesseract_config_id,
            "preprocess_mode": self.preprocess_mode,
        }


@dataclass(frozen=True, slots=True)
class MaxPriceCompositeConfidenceResult:
    raw_confidence: float
    effective_confidence: float
    parse_bonus: float = 0.0
    same_price_bonus: float = 0.0
    digit_agreement_bonus: float = 0.0
    strict_format_bonus: float = 0.0
    suffix_conflict_penalty: float = 0.0
    price_conflict_penalty: float = 0.0
    ratio_penalty: float = 0.0
    malformed_penalty: float = 0.0
    selected_digit_key: str = ""
    candidate_digit_key_counts: dict[str, int] = field(default_factory=dict)
    parsed_price_counts: dict[str, int] = field(default_factory=dict)
    suffix_classes: dict[str, int] = field(default_factory=dict)
    ratio_vs_last: float | None = None
    confidence_algorithm_version: str = CONFIDENCE_ALGORITHM_VERSION
    normalized_candidates: tuple[NormalizedMaxPriceCandidate, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "raw_confidence": self.raw_confidence,
            "effective_confidence": self.effective_confidence,
            "parse_bonus": self.parse_bonus,
            "same_price_bonus": self.same_price_bonus,
            "digit_agreement_bonus": self.digit_agreement_bonus,
            "strict_format_bonus": self.strict_format_bonus,
            "suffix_conflict_penalty": self.suffix_conflict_penalty,
            "price_conflict_penalty": self.price_conflict_penalty,
            "ratio_penalty": self.ratio_penalty,
            "malformed_penalty": self.malformed_penalty,
            "selected_digit_key": self.selected_digit_key,
            "candidate_digit_key_counts": deepcopy(self.candidate_digit_key_counts),
            "parsed_price_counts": deepcopy(self.parsed_price_counts),
            "suffix_classes": deepcopy(self.suffix_classes),
            "ratio_vs_last": self.ratio_vs_last,
            "confidence_algorithm_version": self.confidence_algorithm_version,
            "normalized_candidates": [candidate.to_dict() for candidate in self.normalized_candidates],
        }


class MaxPriceCompositeConfidence:
    def compute(
        self,
        *,
        selected: dict[str, Any],
        candidates: tuple[dict[str, Any], ...] | list[dict[str, Any]],
        last_price_base_value: int | None,
    ) -> MaxPriceCompositeConfidenceResult:
        selected_candidate = normalize_max_price_candidate(selected)
        normalized_candidates = tuple(normalize_max_price_candidate(candidate) for candidate in candidates)
        if not normalized_candidates:
            normalized_candidates = (selected_candidate,)
        if not any(_same_candidate(candidate, selected_candidate) for candidate in normalized_candidates):
            normalized_candidates = (selected_candidate,) + normalized_candidates

        digit_counts = Counter(candidate.digit_key for candidate in normalized_candidates if candidate.digit_key)
        parsed_price_counts = Counter(
            str(candidate.parsed_price_base_value)
            for candidate in normalized_candidates
            if candidate.parsed_price_base_value is not None
        )
        suffix_counts = Counter(candidate.suffix_class for candidate in normalized_candidates if candidate.suffix_class)
        raw_confidence = _confidence_or_zero(selected_candidate.confidence)

        parse_bonus = _parse_bonus(selected_candidate)
        selected_price_key = (
            str(selected_candidate.parsed_price_base_value)
            if selected_candidate.parsed_price_base_value is not None
            else None
        )
        same_price_count = parsed_price_counts.get(selected_price_key or "", 0)
        same_price_bonus = 0.35 if same_price_count >= 3 else 0.25 if same_price_count >= 2 else 0.0
        digit_count = digit_counts.get(selected_candidate.digit_key, 0)
        digit_agreement_bonus = 0.30 if digit_count >= 3 else 0.20 if digit_count >= 2 else 0.0
        strict_format_bonus = (
            0.10 if _STRICT_B_SUFFIX_PRICE_PATTERN.fullmatch(selected_candidate.cleaned_text) else 0.0
        )

        suffix_conflict_penalty = _suffix_conflict_penalty(selected_candidate, normalized_candidates)
        price_conflict_penalty = _price_conflict_penalty(selected_candidate, normalized_candidates)
        ratio_vs_last, ratio_penalty = _ratio_penalty(selected_candidate, last_price_base_value)
        malformed_penalty = (
            -0.30 if _MALFORMED_GROUPING_PATTERN.fullmatch(selected_candidate.cleaned_text) else 0.0
        )
        direct_conflict_penalty = _direct_conflict_penalty(selected_candidate, normalized_candidates)
        price_conflict_penalty += direct_conflict_penalty

        effective = (
            raw_confidence
            + parse_bonus
            + same_price_bonus
            + digit_agreement_bonus
            + strict_format_bonus
            + suffix_conflict_penalty
            + price_conflict_penalty
            + ratio_penalty
            + malformed_penalty
        )
        effective = max(0.0, min(1.0, effective))
        return MaxPriceCompositeConfidenceResult(
            raw_confidence=raw_confidence,
            effective_confidence=effective,
            parse_bonus=parse_bonus,
            same_price_bonus=same_price_bonus,
            digit_agreement_bonus=digit_agreement_bonus,
            strict_format_bonus=strict_format_bonus,
            suffix_conflict_penalty=suffix_conflict_penalty,
            price_conflict_penalty=price_conflict_penalty,
            ratio_penalty=ratio_penalty,
            malformed_penalty=malformed_penalty,
            selected_digit_key=selected_candidate.digit_key,
            candidate_digit_key_counts=dict(sorted(digit_counts.items())),
            parsed_price_counts=dict(sorted(parsed_price_counts.items())),
            suffix_classes=dict(sorted(suffix_counts.items())),
            ratio_vs_last=ratio_vs_last,
            normalized_candidates=normalized_candidates,
        )


def normalize_max_price_candidate(data: dict[str, Any]) -> NormalizedMaxPriceCandidate:
    raw_text = str(data.get("raw_text") or "")
    cleaned_text = str(data.get("cleaned_text") or raw_text).strip()
    values = data.get("parsed_values", {})
    if not isinstance(values, dict):
        values = {}
    parsed_price = values.get("price_base_value")
    if not isinstance(parsed_price, int):
        parsed_price = values.get("order_price_base_value")
    if not isinstance(parsed_price, int):
        parsed_price = _parse_b_suffix_base(cleaned_text)
    return NormalizedMaxPriceCandidate(
        raw_text=raw_text,
        cleaned_text=cleaned_text,
        confidence=_optional_float(data.get("confidence")),
        parse_status=str(data.get("parse_status", "parse_failed")),
        parse_source=str(data.get("parse_source", "not_parsed")),
        parsed_type=str(data.get("parsed_type", "unknown")),
        parsed_price_base_value=parsed_price if isinstance(parsed_price, int) else None,
        digit_key=_digit_key(cleaned_text),
        suffix_class=_suffix_class(cleaned_text),
        tesseract_config_id=(
            str(data.get("tesseract_config_id")) if data.get("tesseract_config_id") is not None else None
        ),
        preprocess_mode=str(data.get("preprocess_mode")) if data.get("preprocess_mode") is not None else None,
    )


def _parse_bonus(candidate: NormalizedMaxPriceCandidate) -> float:
    if candidate.parsed and candidate.parse_source == "direct" and candidate.parsed_type in {"price_b_suffix", "b_suffix"}:
        return 0.35
    if candidate.parsed:
        return 0.20
    return 0.0


def _suffix_conflict_penalty(
    selected: NormalizedMaxPriceCandidate,
    candidates: tuple[NormalizedMaxPriceCandidate, ...],
) -> float:
    conflicts = [
        candidate
        for candidate in candidates
        if candidate.digit_key == selected.digit_key
        and candidate.suffix_class != selected.suffix_class
        and candidate.suffix_class in {"B_SUFFIX", "EIGHT_SUFFIX"}
        and selected.suffix_class in {"B_SUFFIX", "EIGHT_SUFFIX"}
    ]
    if conflicts:
        return 0.0
    suffix_conflicts = [
        candidate
        for candidate in candidates
        if candidate.digit_key == selected.digit_key and candidate.suffix_class != selected.suffix_class
    ]
    parsed_count = sum(1 for candidate in candidates if candidate.parsed)
    if suffix_conflicts and parsed_count <= 1:
        return -0.20
    return 0.0


def _price_conflict_penalty(
    selected: NormalizedMaxPriceCandidate,
    candidates: tuple[NormalizedMaxPriceCandidate, ...],
) -> float:
    selected_confidence = _confidence_or_zero(selected.confidence)
    high_conflicting_digit = [
        candidate
        for candidate in candidates
        if candidate.digit_key
        and selected.digit_key
        and candidate.digit_key != selected.digit_key
        and _confidence_or_zero(candidate.confidence) > selected_confidence
    ]
    high_digit_keys = {
        candidate.digit_key
        for candidate in candidates
        if candidate.digit_key and _confidence_or_zero(candidate.confidence) >= 0.70
    }
    penalty = -0.40 if high_conflicting_digit else 0.0
    if len(high_digit_keys) > 1:
        penalty += -0.70
    return penalty


def _direct_conflict_penalty(
    selected: NormalizedMaxPriceCandidate,
    candidates: tuple[NormalizedMaxPriceCandidate, ...],
) -> float:
    if selected.parse_source == "direct":
        return 0.0
    for candidate in candidates:
        if (
            candidate.parse_source == "direct"
            and candidate.parsed
            and selected.parsed
            and candidate.parsed_price_base_value != selected.parsed_price_base_value
        ):
            return -0.30
    return 0.0


def _ratio_penalty(
    selected: NormalizedMaxPriceCandidate,
    last_price_base_value: int | None,
) -> tuple[float | None, float]:
    if (
        last_price_base_value is None
        or last_price_base_value <= 0
        or selected.parsed_price_base_value is None
    ):
        return None, 0.0
    ratio = selected.parsed_price_base_value / last_price_base_value
    if ratio < 0.70 or ratio > 1.30:
        return ratio, -0.50
    return ratio, 0.0


def _same_candidate(left: NormalizedMaxPriceCandidate, right: NormalizedMaxPriceCandidate) -> bool:
    return (
        left.raw_text == right.raw_text
        and left.cleaned_text == right.cleaned_text
        and left.tesseract_config_id == right.tesseract_config_id
        and left.preprocess_mode == right.preprocess_mode
    )


def _digit_key(text: str) -> str:
    stripped = text.strip()
    if stripped and stripped[-1].upper() in {"B"}:
        stripped = stripped[:-1]
    elif stripped and stripped[-1] == "8":
        stripped = stripped[:-1]
    return "".join(character for character in stripped if character.isdigit())


def _suffix_class(text: str) -> str:
    stripped = text.strip()
    if stripped.upper().endswith("B"):
        return "B_SUFFIX"
    if stripped.endswith("8"):
        return "EIGHT_SUFFIX"
    return "UNKNOWN_SUFFIX"


def _parse_b_suffix_base(text: str) -> int | None:
    if not _STRICT_B_SUFFIX_PRICE_PATTERN.fullmatch(text.strip()):
        return None
    digits = text.strip()[:-1].replace(",", "")
    return int(digits) * 1_000_000_000


def _optional_float(value: Any) -> float | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return max(0.0, min(1.0, float(value)))
    return None


def _confidence_or_zero(value: float | None) -> float:
    return 0.0 if value is None else max(0.0, min(1.0, float(value)))
