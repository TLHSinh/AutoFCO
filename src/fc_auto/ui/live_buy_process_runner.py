from __future__ import annotations

from pathlib import Path
from typing import Any

from fc_auto.ui.command_launch import build_process_invocation
from fc_auto.ui.live_buy_event_parser import LiveBuyEventParser, ParsedLiveBuyEvent

try:  # pragma: no cover - import availability is environment-dependent.
    from PySide6.QtCore import QObject, QProcess, QProcessEnvironment, QTimer, Signal

    PYSIDE_AVAILABLE = True
    _PYSIDE_IMPORT_ERROR: ModuleNotFoundError | None = None
except ModuleNotFoundError as exc:  # pragma: no cover
    QObject = object  # type: ignore[assignment]
    QProcess = object  # type: ignore[assignment]
    QProcessEnvironment = object  # type: ignore[assignment]
    QTimer = object  # type: ignore[assignment]
    Signal = None  # type: ignore[assignment]
    PYSIDE_AVAILABLE = False
    _PYSIDE_IMPORT_ERROR = exc


if PYSIDE_AVAILABLE:

    class LiveBuyProcessRunner(QObject):  # type: ignore[misc]
        stdout_received = Signal(str)
        stderr_received = Signal(str)
        line_received = Signal(str, str)
        event_received = Signal(object)
        running_changed = Signal(bool)
        process_finished = Signal(int)
        process_error = Signal(str)
        arming_phrase_sent = Signal()
        arming_prompt_detected = Signal(str)
        emergency_stopped = Signal()

        def __init__(
            self,
            *,
            project_root: str | Path,
            process: Any | None = None,
            parser: LiveBuyEventParser | None = None,
            parent: QObject | None = None,
        ) -> None:
            super().__init__(parent)
            self.project_root = Path(project_root).resolve()
            self.process = process or QProcess(self)
            self.parser = parser or LiveBuyEventParser()
            self._pending_arming_phrase: str | None = None
            self._arming_sent = False
            self._input_disabled = False
            self._stdout_line_buffer = ""
            self._stderr_line_buffer = ""
            self._connect_process()

        @property
        def is_running(self) -> bool:
            return self.process.state() != QProcess.ProcessState.NotRunning

        def start(
            self,
            arguments: list[str],
            *,
            arming_phrase: str | None = None,
            admin_required: bool = False,
            admin_elevated: bool = True,
        ) -> None:
            if self.is_running:
                raise RuntimeError("A UI-managed process is already running.")
            if admin_required and not admin_elevated:
                raise RuntimeError("ADMIN_REQUIRED_NOT_ELEVATED")
            if not arguments or not all(isinstance(item, str) and item for item in arguments):
                raise ValueError("Process arguments must be a non-empty list of strings.")
            self._pending_arming_phrase = arming_phrase
            self._arming_sent = False
            self._input_disabled = False
            self._stdout_line_buffer = ""
            self._stderr_line_buffer = ""
            invocation = build_process_invocation(arguments, project_root=self.project_root)
            environment = QProcessEnvironment.systemEnvironment()
            if invocation.add_source_pythonpath:
                src_path = str(self.project_root / "src")
                existing = environment.value("PYTHONPATH")
                environment.insert(
                    "PYTHONPATH",
                    src_path if not existing else f"{src_path};{existing}",
                )
            environment.insert("PYTHONUNBUFFERED", "1")
            self.process.setProcessEnvironment(environment)
            self.process.setWorkingDirectory(str(invocation.working_directory))
            self.process.setProcessChannelMode(QProcess.ProcessChannelMode.SeparateChannels)
            self.process.start(invocation.program, list(invocation.arguments))

        def stop(self, *, wait_ms: int = 1500) -> None:
            self._input_disabled = True
            self._pending_arming_phrase = None
            if not self.is_running:
                return
            self.process.terminate()
            # Never block the Qt UI thread while a child process is shutting down.
            QTimer.singleShot(max(0, int(wait_ms)), self._kill_if_running)

        def emergency_stop(self) -> None:
            self._input_disabled = True
            self._pending_arming_phrase = None
            if self.is_running:
                self.process.kill()
            self.emergency_stopped.emit()

        def _kill_if_running(self) -> None:
            if self.is_running:
                self.process.kill()

        def send_arming_phrase(self) -> bool:
            if (
                self._input_disabled
                or self._arming_sent
                or not self._pending_arming_phrase
                or not self.is_running
            ):
                return False
            payload = f"{self._pending_arming_phrase}\n".encode("utf-8")
            written = int(self.process.write(payload))
            if written != len(payload):
                self.process_error.emit("Could not send the complete arming phrase to the workflow.")
                return False
            self._arming_sent = True
            self._pending_arming_phrase = None
            self.arming_phrase_sent.emit()
            return True

        def _connect_process(self) -> None:
            self.process.readyReadStandardOutput.connect(self._read_stdout)
            self.process.readyReadStandardError.connect(self._read_stderr)
            self.process.started.connect(lambda: self.running_changed.emit(True))
            self.process.finished.connect(self._on_finished)
            self.process.errorOccurred.connect(self._on_error)

        def _read_stdout(self) -> None:
            text = bytes(self.process.readAllStandardOutput()).decode("utf-8", errors="replace")
            if not text:
                return
            self.stdout_received.emit(text)
            self._stdout_line_buffer = self._emit_lines(self._stdout_line_buffer + text, "stdout")
            self._send_arm_if_prompted(self._stdout_line_buffer)

        def _read_stderr(self) -> None:
            text = bytes(self.process.readAllStandardError()).decode("utf-8", errors="replace")
            if not text:
                return
            self.stderr_received.emit(text)
            self._stderr_line_buffer = self._emit_lines(self._stderr_line_buffer + text, "stderr")

        def _send_arm_if_prompted(self, chunk: str) -> None:
            phrase = self._pending_arming_phrase
            if phrase and "Type exactly" in chunk and phrase in chunk:
                self.arming_prompt_detected.emit(phrase)
                self.send_arming_phrase()

        def _emit_lines(self, buffer: str, channel: str) -> str:
            normalized = buffer.replace("\r\n", "\n").replace("\r", "\n")
            parts = normalized.split("\n")
            for line in parts[:-1]:
                self._emit_line(line, channel)
            return parts[-1]

        def _emit_line(self, line: str, channel: str) -> None:
            if not line.strip():
                return
            self.line_received.emit(line, channel)
            event: ParsedLiveBuyEvent | None = self.parser.parse_line(line)
            if event is not None:
                self.event_received.emit(event)

        def _on_finished(self, exit_code: int, *args: Any) -> None:
            if self._stdout_line_buffer.strip():
                self._emit_line(self._stdout_line_buffer, "stdout")
            if self._stderr_line_buffer.strip():
                self._emit_line(self._stderr_line_buffer, "stderr")
            self._stdout_line_buffer = ""
            self._stderr_line_buffer = ""
            self._input_disabled = True
            self._pending_arming_phrase = None
            self.running_changed.emit(False)
            self.process_finished.emit(int(exit_code))

        def _on_error(self, error: Any) -> None:
            self.process_error.emit(f"Process error: {error}")

else:

    class LiveBuyProcessRunner:  # type: ignore[no-redef]
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise RuntimeError(
                "PySide6 is required to create LiveBuyProcessRunner."
            ) from _PYSIDE_IMPORT_ERROR
