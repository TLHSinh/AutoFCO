import unittest

from fc_auto.config.config_loader import ConfigLoader
from fc_auto.config.config_validator import ConfigValidator
from fc_auto.domain.errors import ConfigValidationError


class ConfigValidatorTests(unittest.TestCase):
    def test_default_config_is_valid(self) -> None:
        config = ConfigLoader("configs/app.default.yaml").load()

        ConfigValidator().validate_app_config(config)

    def test_invalid_action_type_fails(self) -> None:
        config = ConfigLoader("configs/app.default.yaml").load()
        config["profile"]["action_type"] = "HOLD"

        with self.assertRaises(ConfigValidationError):
            ConfigValidator().validate_app_config(config)

    def test_invalid_reset_expression_fails(self) -> None:
        config = ConfigLoader("configs/app.default.yaml").load()
        config["profile"]["reset_start"] = "L-99"

        with self.assertRaises(ConfigValidationError):
            ConfigValidator().validate_app_config(config)

    def test_invalid_region_fails(self) -> None:
        with self.assertRaises(ConfigValidationError):
            ConfigValidator().validate_region(
                {"name": "max_price", "x": 0, "y": 0, "width": 0, "height": 10}
            )


if __name__ == "__main__":
    unittest.main()
