from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from fc_auto.config.config_loader import ConfigLoader


class ConfigLoaderTests(unittest.TestCase):
    def test_local_config_overrides_default_config(self) -> None:
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            default = root / "default.yaml"
            local = root / "local.yaml"
            default.write_text("version: 1\nprofile:\n  name: Default\n  position: 1\n", encoding="utf-8")
            local.write_text("profile:\n  position: 2\n", encoding="utf-8")

            config = ConfigLoader(default, local).load()

            self.assertEqual(config["profile"]["name"], "Default")
            self.assertEqual(config["profile"]["position"], 2)

    def test_missing_local_config_does_not_crash(self) -> None:
        with TemporaryDirectory() as tmp:
            default = Path(tmp) / "default.yaml"
            default.write_text("version: 1\n", encoding="utf-8")

            self.assertEqual(ConfigLoader(default, Path(tmp) / "missing.yaml").load()["version"], 1)


if __name__ == "__main__":
    unittest.main()
