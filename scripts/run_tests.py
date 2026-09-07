from __future__ import annotations

import sys
import unittest
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    project_path = str(project_root)
    src_path = str(project_root / "src")
    if project_path not in sys.path:
        sys.path.insert(0, project_path)
    if src_path not in sys.path:
        sys.path.insert(0, src_path)

    try:
        import pytest  # type: ignore[import-not-found]
    except ModuleNotFoundError:
        suite = unittest.TestSuite()
        for relative_dir in ("tests/unit", "tests/integration", "tests/e2e_mock"):
            test_dir = project_root / relative_dir
            if test_dir.exists():
                suite.addTests(unittest.defaultTestLoader.discover(str(test_dir), pattern="test*.py"))
        result = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if result.wasSuccessful() else 1

    return int(pytest.main(["tests"]))


if __name__ == "__main__":
    raise SystemExit(main())
