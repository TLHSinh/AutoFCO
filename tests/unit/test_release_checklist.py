import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
CHECKLIST = ROOT / "docs" / "12_release_checklist.md"
README = ROOT / "README.md"


class ReleaseChecklistTests(unittest.TestCase):
    def checklist_text(self) -> str:
        return CHECKLIST.read_text(encoding="utf-8")

    def test_release_checklist_exists_and_is_mock_only(self) -> None:
        text = self.checklist_text()

        self.assertTrue(CHECKLIST.exists())
        self.assertIn("mock/dry-run desktop app only", text)
        self.assertIn("not a real FC Online automation release", text)
        self.assertIn("Real automation status: blocked", text)

    def test_release_checklist_contains_required_verification_commands(self) -> None:
        text = self.checklist_text()

        self.assertIn("python scripts/run_tests.py", text)
        self.assertIn("python scripts/run_dev.py", text)
        self.assertIn("python -m compileall -q src scripts tests", text)
        self.assertIn("python scripts/build_pyinstaller.py", text)

    def test_release_checklist_contains_manual_ui_smoke_steps(self) -> None:
        text = self.checklist_text()

        self.assertIn("The Run tab is visible", text)
        self.assertIn("The Calibration tab is visible", text)
        self.assertIn("The Logs tab is visible", text)
        self.assertIn("Start a mock BUY run", text)
        self.assertIn("Start a mock SELL run", text)
        self.assertIn("Export logs from the Logs panel", text)
        self.assertIn("Reset the UI", text)

    def test_release_checklist_contains_packaging_and_safety_guardrails(self) -> None:
        text = self.checklist_text()

        self.assertIn("Build artifacts must not be committed", text)
        self.assertIn("dist/", text)
        self.assertIn("Perform real mouse clicks", text)
        self.assertIn("Perform real keyboard input", text)
        self.assertIn("Call real OCR engines", text)
        self.assertIn("Capture screenshots", text)
        self.assertIn("Run template matching", text)
        self.assertIn("Run popup detection", text)
        self.assertIn("production safety guards", text)

    def test_release_checklist_contains_known_limitations(self) -> None:
        text = self.checklist_text()

        self.assertIn("Mock/dry-run only", text)
        self.assertIn("Not ready for real FC Online automation", text)
        self.assertIn("Calibration panel is read-only", text)
        self.assertIn("Template matching is blocked", text)
        self.assertIn("popup detection", text)

    def test_readme_points_to_release_checklist(self) -> None:
        text = README.read_text(encoding="utf-8")

        self.assertIn("docs/12_release_checklist.md", text)


if __name__ == "__main__":
    unittest.main()
