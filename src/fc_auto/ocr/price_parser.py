from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re

from fc_auto.domain.errors import PriceParseError


class PriceParser:
    _PRICE_RE = re.compile(
        r"(?<![\d,.])(?:\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)(?![\d,.])"
        r"(?:\s*(?:BP|B|M))?",
        re.IGNORECASE,
    )
    _MALFORMED_SUFFIX_RE = re.compile(r"\d[\d,.]*\s*[A-Za-z]+\s*(?:BP|B|M)?", re.IGNORECASE)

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
        return [_PriceCandidate.from_text(match.group(0)) for match in self._PRICE_RE.finditer(text)]

    def _raise_for_malformed_or_missing(self, text: str) -> None:
        compact = text.replace(" ", "")
        if compact.upper() in {"B", "BP", "M"}:
            raise PriceParseError("Price text contains only a suffix and no numeric value.")
        if self._MALFORMED_SUFFIX_RE.search(text):
            raise PriceParseError("Price text contains malformed numeric price text.")
        raise PriceParseError("Price text does not contain a numeric price.")


class _PriceCandidate:
    _BILLION_MULTIPLIER = 1_000_000_000
    _MILLION_MULTIPLIER = 1_000_000

    def __init__(self, value: int) -> None:
        self.value = value

    @classmethod
    def from_text(cls, text: str) -> "_PriceCandidate":
        without_suffix, multiplier = cls._strip_suffix(text)
        normalized = without_suffix.replace(",", "").replace(" ", "")
        try:
            value = Decimal(normalized) * multiplier
        except InvalidOperation as exc:
            raise PriceParseError("Price candidate is not numeric.") from exc
        if not value.is_finite() or value != value.to_integral_value():
            raise PriceParseError("Price candidate is not numeric.")
        return cls(int(value))

    @classmethod
    def _strip_suffix(cls, text: str) -> tuple[str, int]:
        cleaned = text.strip()
        suffix_match = re.search(r"\s*(BP|B|M)\s*$", cleaned, flags=re.IGNORECASE)
        if suffix_match is None:
            return cleaned, 1

        suffix = suffix_match.group(1).upper()
        multiplier = {
            "B": cls._BILLION_MULTIPLIER,
            "M": cls._MILLION_MULTIPLIER,
            "BP": 1,
        }[suffix]
        return cleaned[: suffix_match.start()].strip(), multiplier


def parse_price(raw_text: str) -> int:
    return PriceParser().parse(raw_text)


def normalize_price_text(raw_text: str) -> str:
    return PriceParser().normalize_price_text(raw_text)
