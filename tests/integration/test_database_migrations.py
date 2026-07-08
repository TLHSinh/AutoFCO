import unittest

from fc_auto.persistence.database import Database
from fc_auto.persistence.migrations import MigrationRunner


class DatabaseMigrationTests(unittest.TestCase):
    def test_migrations_are_not_reapplied(self) -> None:
        with Database(":memory:").connect() as connection:
            runner = MigrationRunner()

            first = runner.apply(connection)
            second = runner.apply(connection)

        self.assertEqual(first, ["001_initial_schema"])
        self.assertEqual(second, [])


if __name__ == "__main__":
    unittest.main()
