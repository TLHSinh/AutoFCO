from pathlib import Path
import unittest


class WorkflowSpecDocumentationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.requirements = Path("docs/01_requirements.md").read_text(encoding="utf-8")
        self.workflows = Path("docs/03_workflows.md").read_text(encoding="utf-8")
        self.screen_reference = Path("docs/09_screen_reference.md").read_text(encoding="utf-8")
        self.ui_scope = Path("docs/14_ui_detector_scope.md").read_text(encoding="utf-8")
        self.combined = "\n".join(
            [
                self.requirements,
                self.workflows,
                self.screen_reference,
                self.ui_scope,
            ]
        )

    def test_manual_favorite_page_precondition_is_documented(self) -> None:
        required_phrases = [
            "favorite-player page is a manual start precondition",
            "user must already have the favorite-player page visible",
            "manually prepared favorite-player page",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.combined)

    def test_no_search_or_navigation_is_documented(self) -> None:
        required_phrases = [
            "The app does not search for players",
            "does not search for the player",
            "does not navigate to TTCN",
            "does not navigate to the favorite-player page",
            "does not open the game",
            "does not select season or upgrade level",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.combined)

    def test_buy_reset_logic_is_documented(self) -> None:
        required_phrases = [
            "Store this value as LastMaxPrice",
            "CurrentMaxPrice",
            "CurrentMaxPrice == LastMaxPrice",
            "CurrentMaxPrice != LastMaxPrice",
            "Verify PriceInput == CurrentMaxPrice",
            "Formal BUY success rule: price == CurrentMaxPrice and quantity < 5",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.workflows)

    def test_sell_reset_logic_is_documented(self) -> None:
        required_phrases = [
            "Store this value as LastMinPrice",
            "CurrentMinPrice",
            "CurrentMinPrice == LastMinPrice",
            "CurrentMinPrice != LastMinPrice",
            "Verify PriceInput == CurrentMinPrice",
            "Formal SELL success rule: price == CurrentMinPrice and quantity < 3",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.workflows)

    def test_buy_and_sell_verification_rows_are_documented(self) -> None:
        required_phrases = [
            "BUY order-table last-row verification: `B08`",
            "SELL order-table first-row verification: `S08`",
            "Read the last row",
            "Read the first row",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.workflows)

    def test_future_click_source_and_template_role_are_documented(self) -> None:
        combined_lower = self.combined.lower()
        required_phrases = [
            "future real clicks should use semantic region centers",
            "template centers must not be the default click source",
            "template matching is supporting evidence",
            "not the default click source",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, combined_lower)

    def test_ui_detector_scope_marks_favorite_detection_as_preflight(self) -> None:
        required_phrases = [
            "UI detection for `favorite_page`, `buy_open_button`, and `sell_open_button` is diagnostic or preflight evidence",
            "not a requirement to automate navigation to the favorite-player page",
            "Favorite-page and open-button ROI readiness is preflight evidence only",
        ]
        for phrase in required_phrases:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, self.ui_scope)


if __name__ == "__main__":
    unittest.main()
