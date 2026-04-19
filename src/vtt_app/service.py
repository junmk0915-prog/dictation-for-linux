from __future__ import annotations

from dataclasses import dataclass
import logging
from pathlib import Path
import threading
import time

from .config import AppConfig
from .dashscope import DashScopePolisher
from .injection import DeliveryResult, TextInjector
from .recording import ArecordRecorder
from .whisper_runner import WhisperCliTranscriber

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class LastResult:
    audio_path: str | None = None
    transcript_raw: str | None = None
    transcript_final: str | None = None
    delivered: bool = False
    message: str | None = None
    polish_requested: bool = False
    polish_applied: bool = False
    polish_provider: str | None = None
    polish_error: str | None = None
    error: str | None = None

    def to_dict(self) -> dict[str, str | bool | None]:
        return {
            "audio_path": self.audio_path,
            "transcript_raw": self.transcript_raw,
            "transcript_final": self.transcript_final,
            "delivered": self.delivered,
            "message": self.message,
            "polish_requested": self.polish_requested,
            "polish_applied": self.polish_applied,
            "polish_provider": self.polish_provider,
            "polish_error": self.polish_error,
            "error": self.error,
        }


class BackendService:
    def __init__(self, config: AppConfig) -> None:
        self._config = config
        self._config.runtime_dir.mkdir(parents=True, exist_ok=True)
        self._config.socket_path.parent.mkdir(parents=True, exist_ok=True)
        self._recorder = ArecordRecorder(config.recording)
        self._transcriber = WhisperCliTranscriber(config.whisper)
        self._polisher = DashScopePolisher(config.dashscope)
        self._injector = TextInjector(config.injection)
        self._lock = threading.RLock()
        self._timer: threading.Timer | None = None
        self._last_result = LastResult()

    def status(self) -> dict[str, object]:
        with self._lock:
            session = self._recorder.session
            return {
                "recording": self._recorder.is_recording,
                "started_at": session.started_at if session else None,
                "audio_path": str(session.output_path) if session else None,
                "max_seconds": self._config.recording.max_seconds,
                "auto_deliver": self._config.injection.auto_deliver,
                "dashscope_enabled": self._config.dashscope.enabled,
                "last_result": self._last_result.to_dict(),
            }

    def start_recording(self, max_seconds: int | None = None) -> dict[str, object]:
        with self._lock:
            if self._recorder.is_recording:
                raise RuntimeError("recording is already active")

            effective_max_seconds = max_seconds or self._config.recording.max_seconds
            output_path = self._config.runtime_dir / f"capture-{int(time.time())}.wav"
            session = self._recorder.start(output_path)

            self._timer = threading.Timer(effective_max_seconds, self._auto_stop)
            self._timer.daemon = True
            self._timer.start()

            logger.info("recording started: path=%s max_seconds=%s", output_path, effective_max_seconds)
            return {
                "recording": True,
                "audio_path": str(session.output_path),
                "max_seconds": effective_max_seconds,
            }

    def stop_recording(self, polish: bool | None = None, deliver: bool | None = None) -> dict[str, object]:
        with self._lock:
            if not self._recorder.is_recording:
                logger.info("stop_recording called but recording is not active; ignoring")
                return {"recording": False, "message": "recording was not active"}

            if self._timer:
                self._timer.cancel()
                self._timer = None

            audio_path = self._recorder.stop()

        logger.info("recording stopped: path=%s", audio_path)
        return self._finalize_audio(audio_path, polish=polish, deliver=deliver)

    def transcribe_file(self, audio_path: str, polish: bool | None = None, deliver: bool | None = None) -> dict[str, object]:
        return self._finalize_audio(Path(audio_path), polish=polish, deliver=deliver)

    def _auto_stop(self) -> None:
        logger.info("auto-stop timer fired")
        try:
            self.stop_recording()
        except Exception as exc:
            logger.error("auto-stop failed: %s", exc, exc_info=True)

    def _finalize_audio(self, audio_path: Path, polish: bool | None, deliver: bool | None) -> dict[str, object]:
        logger.info("transcribing: path=%s", audio_path)
        try:
            transcript_raw = self._transcriber.transcribe(audio_path, self._config.recording.language)
        except Exception as exc:
            logger.error("transcription failed: %s", exc)
            with self._lock:
                self._last_result = LastResult(
                    audio_path=str(audio_path),
                    delivered=False,
                    message="transcription failed",
                    error=str(exc),
                )
            raise

        use_polish = self._config.dashscope.enabled if polish is None else polish
        transcript_final = transcript_raw
        polish_error = None
        polish_applied = False
        polish_provider = None

        if use_polish:
            try:
                transcript_final = self._polisher.polish(transcript_raw, self._config.recording.language)
                polish_applied = True
                polish_provider = f"dashscope:{self._config.dashscope.model}"
                logger.info("polish applied via %s", polish_provider)
            except Exception as exc:
                polish_error = str(exc)
                logger.warning("polish failed: %s", exc)

        use_deliver = self._config.injection.auto_deliver if deliver is None else deliver
        delivery_result: DeliveryResult | None = None
        if use_deliver:
            delivery_result = self._injector.deliver(transcript_final)

        message = delivery_result.message if delivery_result else None
        delivered = delivery_result.delivered if delivery_result else False

        logger.info(
            "finalize complete: chars=%d polish=%s delivered=%s",
            len(transcript_final),
            polish_applied,
            delivered,
        )

        with self._lock:
            self._last_result = LastResult(
                audio_path=str(audio_path),
                transcript_raw=transcript_raw,
                transcript_final=transcript_final,
                delivered=delivered,
                message=message,
                polish_requested=use_polish,
                polish_applied=polish_applied,
                polish_provider=polish_provider,
                polish_error=polish_error,
                error=None,
            )

        return {
            "audio_path": str(audio_path),
            "transcript_raw": transcript_raw,
            "transcript_final": transcript_final,
            "delivered": delivered,
            "delivery": delivery_result.to_dict() if delivery_result else None,
            "polish_requested": use_polish,
            "polish_applied": polish_applied,
            "polish_provider": polish_provider,
            "polish_error": polish_error,
        }