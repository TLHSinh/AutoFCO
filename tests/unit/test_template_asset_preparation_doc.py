from pathlib import Path
import unittest


class TemplateAssetPreparationDocTests(unittest.TestCase):
    def setUp(self) -> None:
        self.doc_path = Path("docs/13_template_asset_preparation.md")
        self.doc_text = self.doc_path.read_text(encoding="utf-8")

    def test_template_asset_preparation_guide_exists(self) -> None:
        self.assertTrue(self.doc_path.exists())

    def test_guide_states_template_matcher_is_blocked(self) -> None:
        self.assertIn("T-038 Template Matcher", self.doc_text)
        self.assertIn("remains blocked", self.doc_text)
        self.assertIn("reviewed, and approved", self.doc_text)

    def test_guide_lists_required_template_filenames(self) -> None:
        required_names = [
            "favorite_list_area.png",
            "favorite_row_1.png",
            "favorite_row_2.png",
            "buy_button.png",
            "sell_button.png",
            "buy_window.png",
            "buy_max_price_label_or_region.png",
            "buy_price_input.png",
            "buy_quantity_input.png",
            "buy_confirm_button.png",
            "buy_cancel_button.png",
            "buy_order_table.png",
            "buy_order_table_last_row.png",
            "sell_window.png",
            "sell_min_price_label_or_region.png",
            "sell_price_input.png",
            "sell_quantity_input.png",
            "sell_confirm_button.png",
            "sell_cancel_button.png",
            "sell_order_table.png",
            "sell_order_table_first_row.png",
            "success_popup.png",
            "error_popup.png",
        ]
        for filename in required_names:
            with self.subTest(filename=filename):
                self.assertIn(filename, self.doc_text)

    def test_guide_documents_asset_directories(self) -> None:
        self.assertIn("assets/screenshots/reference/", self.doc_text)
        self.assertIn("assets/screenshots/annotated/", self.doc_text)
        self.assertIn("assets/templates/fc_online/", self.doc_text)

    def test_guide_documents_quality_requirements(self) -> None:
        required_phrases = [
            "stable UI scale and resolution",
            "cursor overlap",
            "compression artifacts",
            "Cropped tight enough",
            "multiple states",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.doc_text)

    def test_guide_documents_manual_safety_guardrails(self) -> None:
        guardrails = [
            "must not use template matching",
            "capture screenshots",
            "call OCR",
            "click",
            "type",
            "No real automation is enabled",
        ]
        for guardrail in guardrails:
            with self.subTest(guardrail=guardrail):
                self.assertIn(guardrail, self.doc_text)

    def test_readme_points_to_template_asset_guide(self) -> None:
        readme_text = Path("README.md").read_text(encoding="utf-8")
        self.assertIn("docs/13_template_asset_preparation.md", readme_text)
        self.assertIn("T-038 Template Matcher", readme_text)


if __name__ == "__main__":
    unittest.main()
