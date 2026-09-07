from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import subprocess
import sys

from fc_auto.runtime_paths import app_root, bundled_cli_executable, is_frozen_app


SCRIPT_CLI_COMMANDS: dict[str, str] = {
    "scripts/run_live_buy_workflow.py": "run-live-buy-workflow",
    "scripts/check_game_window.py": "check-game-window",
    "scripts/inspect_game_geometry.py": "inspect-game-geometry",
    "scripts/benchmark_digit_templates.py": "benchmark-digit-templates",
    "scripts/capture_fixed_profile_regions.py": "capture-fixed-profile-regions",
}


@dataclass(frozen=True, slots=True)
class ProcessInvocation:
    program: str
    arguments: tuple[str, ...]
    working_directory: Path
    add_source_pythonpath: bool

    def preview(self) -> str:
        return subprocess.list2cmdline([self.program, *self.arguments])


def build_process_invocation(arguments: list[str], *, project_root: str | Path) -> ProcessInvocation:
    if not arguments:
        raise ValueError("Process arguments must be a non-empty list of strings.")
    root = Path(project_root).resolve()
    if not is_frozen_app():
        return ProcessInvocation(
            program=sys.executable,
            arguments=tuple(arguments),
            working_directory=root,
            add_source_pythonpath=True,
        )

    script = arguments[0]
    cli_command = SCRIPT_CLI_COMMANDS.get(script)
    if cli_command is None:
        return ProcessInvocation(
            program=sys.executable,
            arguments=tuple(arguments),
            working_directory=app_root(),
            add_source_pythonpath=False,
        )
    cli_program = bundled_cli_executable()
    if not cli_program.exists():
        cli_program = Path(sys.executable).resolve()
    return ProcessInvocation(
        program=str(cli_program),
        arguments=("--fc-auto-cli", cli_command, *arguments[1:]),
        working_directory=app_root(),
        add_source_pythonpath=False,
    )


def preview_command(arguments: list[str], *, project_root: str | Path) -> str:
    return build_process_invocation(arguments, project_root=project_root).preview()
