from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import subprocess
import time

from .config import RecordingConfig

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class RecordingSession:
    output_path: Path
    started_at: float


class ArecordRecorder:
    def __init__(self, config: RecordingConfig) -> None:
        self._config = config
        self._process: subprocess.Popen[bytes] | None = None
        self._session: RecordingSession | None = None

    @property
    def is_recording(self) -> bool:
        return self._process is not None and self._process.poll() is None

    @property
    def session(self) -> RecordingSession | None:
        return self._session

    def start(self, output_path: Path) -> RecordingSession:
        if self.is_recording:
            raise RuntimeError("recording is already in progress")

        output_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            "arecord",
            "-q",
            "-D",
            self._config.device,
            "-t",
            "wav",
            "-f",
            self._config.format,
            "-c",
            str(self._config.channels),
            "-r",
            str(self._config.sample_rate),
            str(output_path),
        ]

        self._process = subprocess.Popen(
            command,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
        )

        logger.debug("arecord command: %s", command)

        # arecord can fail immediately if the selected capture device is unavailable.
        time.sleep(0.15)
        if self._process.poll() is not None:
            stderr_output = self._process.stderr.read().decode("utf-8", errors="ignore") if self._process.stderr else ""
            self._process = None
            error_msg = f"arecord failed to start: {stderr_output.strip() or 'unknown ALSA error'}"
            logger.error("%s", error_msg)
            raise RuntimeError(error_msg)

        self._session = RecordingSession(output_path=output_path, started_at=time.monotonic())
        logger.info("arecord started: device=%s output=%s", self._config.device, output_path)
        return self._session

    def _stop_exit_is_acceptable(self, process: subprocess.Popen[bytes], session: RecordingSession, stderr_output: str) -> bool:
        if process.returncode in (0, -2, -15):
            return True

        interrupted_markers = (
            "Interrupted system call",
            "pcm_read",
        )
        has_interrupted_error = any(marker in stderr_output for marker in interrupted_markers)
        has_audio_file = session.output_path.exists() and session.output_path.stat().st_size > 44

        # Some arecord backends exit 1 when interrupted during capture even though
        # the WAV file is finalized and usable.
        return process.returncode == 1 and has_audio_file and (has_interrupted_error or not stderr_output.strip())

    def stop(self) -> Path:
        if self._process is None or self._session is None:
            raise RuntimeError("recording is not active")

        process = self._process
        session = self._session

        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)

        stderr_output = process.stderr.read().decode("utf-8", errors="ignore") if process.stderr else ""

        self._process = None
        self._session = None

        if not self._stop_exit_is_acceptable(process, session, stderr_output):
            error_msg = f"arecord failed with exit code {process.returncode}: {stderr_output.strip()}"
            logger.error("%s", error_msg)
            raise RuntimeError(error_msg)

        duration = time.monotonic() - session.started_at
        logger.info("arecord stopped: duration=%.1fs exit=%d path=%s", duration, process.returncode, session.output_path)
        if stderr_output.strip():
            logger.debug("arecord stderr: %s", stderr_output.strip())
        return session.output_path