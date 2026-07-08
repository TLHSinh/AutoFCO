from __future__ import annotations

import argparse
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_PATH = str(PROJECT_ROOT / "src")
if SRC_PATH not in sys.path:
    sys.path.insert(0, SRC_PATH)

from fc_auto.persistence.database import Database
from fc_auto.persistence.migrations import MigrationRunner


def main() -> int:
    parser = argparse.ArgumentParser(description="Apply FC Auto SQLite migrations.")
    parser.add_argument("--database", default="data/app.sqlite3")
    args = parser.parse_args()

    database = Database(Path(args.database))
    with database.connect() as connection:
        applied = MigrationRunner().apply(connection)

    if applied:
        print(f"Applied migrations: {', '.join(applied)}")
    else:
        print("No pending migrations.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
