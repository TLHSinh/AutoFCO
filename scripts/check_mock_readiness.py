from __future__ import annotations

from pathlib import Path
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = REPO_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from fc_auto.workflow.mock_readiness import MockCompletionReadinessChecker


def main() -> int:
    report = MockCompletionReadinessChecker().check()
    print("Mock Completion Readiness")
    print(f"Readiness: {'READY' if report.ready else 'BLOCKED'}")
    print(f"Contracts: {report.contracts_status}")
    print(f"Reset service: {report.reset_service_status}")
    print(f"Fake scenarios: {report.fake_scenario_status}")
    print(f"BUY mock E2E: {report.buy_e2e_status}")
    print(f"SELL mock E2E: {report.sell_e2e_status}")
    print(f"Failure scenarios: {report.failure_scenarios_status}")
    print(f"Safety: {report.safety_status}")
    print(f"Next phase: {report.next_phase}")
    return 0 if report.ready else 1


if __name__ == "__main__":
    raise SystemExit(main())
