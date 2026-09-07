import unittest

from fc_auto.domain.errors import PriceParseError
from fc_auto.ocr.price_parser import PriceParser, normalize_price_text, parse_price


class PriceParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = PriceParser()

    def test_parse_comma_price_with_b_suffix(self) -> None:
        self.assertEqual(self.parser.parse("140,000B"), 140000000000000)

    def test_parse_plain_price_with_b_suffix(self) -> None:
        self.assertEqual(self.parser.parse("114000B"), 114000000000000)

    def test_parse_large_comma_price_with_bp_suffix(self) -> None:
        self.assertEqual(self.parser.parse("1,200,000,000 BP"), 1200000000)

    def test_parse_spaced_price_with_suffix(self) -> None:
        self.assertEqual(self.parser.parse(" 140,000 B "), 140000000000000)

    def test_parse_plain_price_without_suffix(self) -> None:
        self.assertEqual(self.parser.parse("140000"), 140000)

    def test_parse_price_with_surrounding_label(self) -> None:
        self.assertEqual(self.parser.parse("Gia toi da 140,000B"), 140000000000000)

    def test_parse_price_with_colon_label(self) -> None:
        self.assertEqual(self.parser.parse("Gia: 1,200,000 BP"), 1200000)

    def test_b_suffix_and_bp_suffix_are_distinct_units(self) -> None:
        self.assertEqual(self.parser.parse("140,000 BP"), 140000)
        self.assertEqual(self.parser.parse("140,000B"), 140000000000000)

    def test_compact_decimal_b_suffix_uses_exact_billion_multiplier(self) -> None:
        self.assertEqual(self.parser.parse("1.22B"), 1_220_000_000)
        self.assertEqual(self.parser.parse("30.9 B"), 30_900_000_000)

    def test_m_suffix_uses_million_multiplier(self) -> None:
        self.assertEqual(self.parser.parse("168M"), 168_000_000)
        self.assertEqual(self.parser.parse("680 M"), 680_000_000)

    def test_malformed_decimal_or_decimal_comma_is_rejected(self) -> None:
        for raw_text in ("1.234B", "1,22B", ".22B", "1.B"):
            with self.subTest(raw_text=raw_text), self.assertRaises(PriceParseError):
                self.parser.parse(raw_text)

    def test_empty_string_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("")

    def test_text_without_numeric_price_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("abc")

    def test_suffix_only_b_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("B")

    def test_suffix_only_bp_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("BP")

    def test_suffix_only_m_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("M")

    def test_malformed_price_text_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("140,abcB")

    def test_ambiguous_multiple_different_prices_raise(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("100 200 300")

    def test_text_with_multiple_different_candidates_raises(self) -> None:
        with self.assertRaises(PriceParseError):
            self.parser.parse("Min 100,000B Max 200,000B")

    def test_parser_returns_int(self) -> None:
        value = self.parser.parse("140,000B")

        self.assertIsInstance(value, int)

    def test_normalize_price_text_returns_digits(self) -> None:
        self.assertEqual(self.parser.normalize_price_text(" 140,000 B "), "140000000000000")

    def test_module_helpers(self) -> None:
        self.assertEqual(parse_price("114000B"), 114000000000000)
        self.assertEqual(normalize_price_text("114000B"), "114000000000000")


if __name__ == "__main__":
    unittest.main()
