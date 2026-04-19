from __future__ import annotations

import logging
import os
from pathlib import Path
import subprocess
import tempfile

from .config import WhisperConfig

logger = logging.getLogger(__name__)


class WhisperCliTranscriber:
    def __init__(self, config: WhisperConfig) -> None:
        self._config = config

    def _build_environment(self) -> dict[str, str]:
        environment = os.environ.copy()
        build_root = self._config.binary_path.resolve().parent.parent
        library_dirs = [
            build_root / "src",
            build_root / "ggml" / "src",
            build_root / "ggml" / "src" / "ggml-cpu",
        ]

        existing = environment.get("LD_LIBRARY_PATH", "")
        merged_parts = [str(path) for path in library_dirs if path.exists()]
        if existing:
            merged_parts.append(existing)
        if merged_parts:
            environment["LD_LIBRARY_PATH"] = ":".join(merged_parts)
        return environment

    def transcribe(self, audio_path: Path, language: str) -> str:
        if not self._config.binary_path.exists():
            raise FileNotFoundError(f"whisper binary not found: {self._config.binary_path}")

        if not self._config.model_path.exists():
            raise FileNotFoundError(f"whisper model not found: {self._config.model_path}")

        if self._config.model_path.name.startswith("for-tests-"):
            raise RuntimeError(
                "configured whisper model is a whisper.cpp test fixture and cannot produce real transcripts; "
                "download a real model such as whisper.cpp/models/ggml-base.bin"
            )

        with tempfile.TemporaryDirectory(prefix="vtt-whisper-") as temp_dir:
            output_stem = Path(temp_dir) / "transcript"
            command = [
                str(self._config.binary_path),
                "-np",
                "-nt",
                "-otxt",
                "-of",
                str(output_stem),
                "-t",
                str(self._config.threads),
                "-m",
                str(self._config.model_path),
                "-l",
                language,
                "-f",
                str(audio_path),
            ]

            if self._config.translate_to_english:
                command.append("-tr")

            if not self._config.use_gpu:
                command.append("-ng")

            if self._config.flash_attention:
                command.append("-fa")
            else:
                command.append("-nfa")

            result = subprocess.run(
                command,
                check=False,
                capture_output=True,
                text=True,
                env=self._build_environment(),
            )
            logger.debug("whisper-cli exit=%d", result.returncode)
            if result.stderr.strip():
                logger.debug("whisper-cli stderr: %s", result.stderr.strip())

            if result.returncode != 0:
                error_msg = result.stderr.strip() or result.stdout.strip() or "whisper-cli failed"
                logger.error("transcription error: %s", error_msg)
                raise RuntimeError(error_msg)

            transcript_path = output_stem.with_suffix(".txt")
            if not transcript_path.exists():
                logger.error("whisper-cli did not produce the expected transcript file")
                raise RuntimeError("whisper-cli did not produce the expected transcript file")

            transcript = transcript_path.read_text(encoding="utf-8").strip()
            if not transcript:
                logger.warning("whisper-cli returned an empty transcript")
                raise RuntimeError("whisper-cli returned an empty transcript; the recording was likely too short or silent")

            logger.info("transcription done: chars=%d", len(transcript))
            return transcript