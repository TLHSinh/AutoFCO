import unittest

from fc_auto.persistence.database import Database
from fc_auto.persistence.migrations import MigrationRunner


class DatabaseSchemaTests(unittest.TestCase):
    def test_initial_schema_creates_required_tables(self) -> None:
        with Database(":memory:").connect() as connection:
            MigrationRunner().apply(connection)
            rows = connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()

        table_names = {row["name"] for row in rows}
        self.assertTrue(
            {
                "schema_migrations",
                "profiles",
                "profile_regions",
                "workflow_runs",
                "workflow_events",
                "ocr_results",
                "app_settings",
                "error_reports",
            }.issubset(table_names)
        )


if __name__ == "__main__":
    unittest.main()
