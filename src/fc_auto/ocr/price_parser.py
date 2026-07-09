from __future__ import annotations

import re

from fc_auto.domain.errors import PriceParseError


class PriceParser:
    _COMMA_PRICE_RE = re.compile(r"(?<![\d,])\d{1,3}(?:,\d{3})+(?![\d,])(?:\s*(?:BP|B))?", re.IGNORECASE)
    _PLAIN_PRICE_RE = re.compile(r"(?<![\d,])\d+(?![\d,])(?:\s*(?:BP|B))?", re.IGNORECASE)
    _MALFORMED_SUFFIX_RE = re.compile(r"\d[\d,]*\s*[A-Za-z]+\s*(?:BP|B)?", re.IGNORECASE)

    def parse(self, raw_text: str) -> int:
        normalized = self.normalize_price_text(raw_text)
        return int(normalized)

    def normalize_price_text(self, raw_text: str) -> str:
        if raw_text is None:
            raise PriceParseError("Price text is required.")
        text = raw_text.strip()
        if not text:
            raise PriceParseError("Price text is empty.")

        candidates = self._extract_candidates(text)
        if not candidates:
            self._raise_for_malformed_or_missing(text)

        unique_values = {candidate.value for candidate in candidates}
        if len(unique_values) > 1:
            raise PriceParseError("Price text contains multiple different price candidates.")
        if len(candidates) > 1:
            raise PriceParseError("Price text contains multiple price candidates.")
        return str(candidates[0].value)

    def _extract_candidates(self, text: str) -> list["_PriceCandidate"]:
        candidates: list[_PriceCandidate] = []
        consumed_ranges: list[range] = []

        for match in self._COMMA_PRICE_RE.finditer(text):
            candidates.append(_PriceCandidate.from_text(match.group(0)))
            consumed_ranges.append(range(match.start(), match.end()))

        for match in self._PLAIN_PRICE_RE.finditer(text):
            if self._overlaps(match.start(), match.end(), consumed_ranges):
                continue
            candidates.append(_PriceCandidate.from_text(match.group(0)))

        return candidates

    def _raise_for_malformed_or_missing(self, text: str) -> None:
        compact = text.replace(" ", "")
        if compact.upper() in {"B", "BP"}:
            raise PriceParseError("Price text contains only a suffix and no numeric value.")
        if self._MALFORMED_SUFFIX_RE.search(text):
            raise PriceParseError("Price text contains malformed numeric price text.")
        raise PriceParseError("Price text does not contain a numeric price.")

    def _overlaps(self, start: int, end: int, consumed_ranges: list[range]) -> bool:
        return any(start in consumed_range or (end - 1) in consumed_range for consumed_range in consumed_ranges)


class _PriceCandidate:
    _BILLION_MULTIPLIER = 1_000_000_000

    def __init__(self, value: int) -> None:
        self.value = value

    @classmethod
    def from_text(cls, text: str) -> "_PriceCandidate":
        without_suffix, multiplier = cls._strip_suffix(text)
        normalized = without_suffix.replace(",", "").replace(" ", "")
        if not normalized.isdigit():
            raise PriceParseError("Price candidate is not numeric.")
        return cls(int(normalized) * multiplier)

    @classmethod
    def _strip_suffix(cls, text: str) -> tuple[str, int]:
        cleaned = text.strip()
        suffix_match = re.search(r"\s*(BP|B)\s*$", cleaned, flags=re.IGNORECASE)
        if suffix_match is None:
            return cleaned, 1

        suffix = suffix_match.group(1).upper()
        multiplier = cls._BILLION_MULTIPLIER if suffix == "B" else 1
        return cleaned[: suffix_match.start()].strip(), multiplier


def parse_price(raw_text: str) -> int:
    return PriceParser().parse(raw_text)


def normalize_price_text(raw_text: str) -> str:
    return PriceParser().normalize_price_text(raw_text)
