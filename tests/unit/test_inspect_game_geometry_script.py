from __future__ import annotations

import importlib.util
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = ROOT / "scripts/inspect_game_geometry.py"


def load_script():
    spec = importlib.util.spec_from_file_location("inspect_game_geometry", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class InspectGameGeometryScriptTests(unittest.TestCase):
    def setUp(self) -> None:
        self.script = load_script()

    def test_parser_exposes_registry_and_title_options(self) -> None:
        args = self.script.build_parser().parse_args(
            [
                "--title-contains",
                "FC ONLINE",
                "--profile-registry",
                "configs/fixed_profiles/profile_registry.json",
                "--profile-size-tolerance-px",
                "6",
            ]
        )
        self.assertEqual(args.title_contains, "FC ONLINE")
        self.assertEqual(args.profile_registry, Path("configs/fixed_profiles/profile_registry.json"))
        self.assertEqual(args.profile_size_tolerance_px, 6)

    def test_source_is_read_only_diagnostic(self) -> None:
        source = SCRIPT_PATH.read_text(encoding="utf-8")
        self.assertIn("no clicks, no OCR, no submit", source)
        self.assertNotIn("SetForegroundWindow", source)
        self.assertNotIn("ActionExecutor", source)
        self.assertNotIn("type_text", source)
        self.assertNotIn("packet", source)
        self.assertNotIn("hook", source)
        self.assertNotIn("anti-cheat", source)
        self.assertIn("PROFILE_AUTO_MATCH_TOLERANCE", source)
        self.assertIn("PROFILE_AUTO_MATCH_DELTA_TOO_LARGE", source)


if __name__ == "__main__":
    unittest.main()
