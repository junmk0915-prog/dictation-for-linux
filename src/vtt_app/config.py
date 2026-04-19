from __future__ import annotations

from dataclasses import dataclass
import json
import os
from pathlib import Path
from typing import Any


APP_NAME = "vtt-app"
WORKSPACE_ROOT = Path(__file__).resolve().parents[2]
WHISPER_ROOT = WORKSPACE_ROOT / "whisper.cpp"


def _strip_optional_quotes(value: str) -> str:
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
        return value[1:-1]
    return value


def _load_env_file(env_path: Path) -> None:
    if not env_path.exists():
        return

    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue

        key, value = stripped.split("=", 1)
        key = key.strip()
        if not key or key in os.environ:
            continue

        os.environ[key] = _strip_optional_quotes(value.strip())


def _expand_path(value: str) -> Path:
    return Path(os.path.expandvars(os.path.expanduser(value))).resolve()


def _default_state_dir() -> Path:
    state_home = os.environ.get("XDG_STATE_HOME")
    if state_home:
        return Path(state_home) / APP_NAME
    return Path.home() / ".local" / "state" / APP_NAME


def _resolve_existing_path(candidates: list[Path], fallback: Path) -> Path:
    for candidate in candidates:
        if candidate.exists():
            return candidate
    return fallback


@dataclass(slots=True)
class RecordingConfig:
    sample_rate: int = 16000
    channels: int = 1
    format: str = "S16_LE"
    max_seconds: int = 120
    device: str = "default"
    language: str = "auto"


@dataclass(slots=True)
class WhisperConfig:
    binary_path: Path
    model_path: Path
    threads: int = 4
    translate_to_english: bool = False
    use_gpu: bool = True
    flash_attention: bool = True


@dataclass(slots=True)
class DashScopeConfig:
    enabled: bool = False
    api_key_env: str = "DASHSCOPE_API_KEY"
    base_url: str = "https://dashscope-intl.aliyuncs.com/compatible-mode/v1"
    model: str = "qwen-plus"
    system_prompt: str = (
        "You clean up speech-to-text output. Preserve meaning, language, names, and wording. "
        "Only fix punctuation, spacing, casing, and obvious recognition artifacts. Do not add facts."
    )
    timeout_seconds: int = 20


@dataclass(slots=True)
class InjectionConfig:
    clipboard_command: list[str] | None = None
    paste_command: list[str] | None = None
    auto_deliver: bool = False


@dataclass(slots=True)
class AppConfig:
    socket_path: Path
    runtime_dir: Path
    recording: RecordingConfig
    whisper: WhisperConfig
    dashscope: DashScopeConfig
    injection: InjectionConfig


def _default_whisper_binary() -> Path:
    return _resolve_existing_path(
        [
            WHISPER_ROOT / "build" / "bin" / "whisper-cli",
            WHISPER_ROOT / "build" / "bin" / "main",
        ],
        WHISPER_ROOT / "build" / "bin" / "whisper-cli",
    )


def _default_whisper_model() -> Path:
    return _resolve_existing_path(
        [
            WHISPER_ROOT / "models" / "ggml-base.bin",
            WHISPER_ROOT / "models" / "ggml-small.bin",
        ],
        WHISPER_ROOT / "models" / "ggml-base.bin",
    )


def default_config() -> AppConfig:
    state_dir = _default_state_dir()
    return AppConfig(
        socket_path=state_dir / "vtt.sock",
        runtime_dir=state_dir / "runtime",
        recording=RecordingConfig(),
        whisper=WhisperConfig(
            binary_path=_default_whisper_binary(),
            model_path=_default_whisper_model(),
        ),
        dashscope=DashScopeConfig(),
        injection=InjectionConfig(),
    )


def _merge_dict(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = _merge_dict(merged[key], value)
        else:
            merged[key] = value
    return merged


def _apply_env_overrides(raw: dict[str, Any]) -> dict[str, Any]:
    whisper = dict(raw["whisper"])
    dashscope = dict(raw["dashscope"])
    injection = dict(raw["injection"])

    if "VTT_WHISPER_BINARY" in os.environ:
        whisper["binary_path"] = os.environ["VTT_WHISPER_BINARY"]

    if "VTT_WHISPER_MODEL" in os.environ:
        whisper["model_path"] = os.environ["VTT_WHISPER_MODEL"]

    if "DASHSCOPE_BASE_URL" in os.environ:
        dashscope["base_url"] = os.environ["DASHSCOPE_BASE_URL"]

    if "DASHSCOPE_MODEL" in os.environ:
        dashscope["model"] = os.environ["DASHSCOPE_MODEL"]

    if "DASHSCOPE_SYSTEM_PROMPT" in os.environ:
        dashscope["system_prompt"] = os.environ["DASHSCOPE_SYSTEM_PROMPT"]

    if "VTT_AUTO_DELIVER" in os.environ:
        injection["auto_deliver"] = os.environ["VTT_AUTO_DELIVER"].strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }

    raw["whisper"] = whisper
    raw["dashscope"] = dashscope
    raw["injection"] = injection
    return raw


def _serialize_defaults(config: AppConfig) -> dict[str, Any]:
    return {
        "socket_path": str(config.socket_path),
        "runtime_dir": str(config.runtime_dir),
        "recording": {
            "sample_rate": config.recording.sample_rate,
            "channels": config.recording.channels,
            "format": config.recording.format,
            "max_seconds": config.recording.max_seconds,
            "device": config.recording.device,
            "language": config.recording.language,
        },
        "whisper": {
            "binary_path": str(config.whisper.binary_path),
            "model_path": str(config.whisper.model_path),
            "threads": config.whisper.threads,
            "translate_to_english": config.whisper.translate_to_english,
            "use_gpu": config.whisper.use_gpu,
            "flash_attention": config.whisper.flash_attention,
        },
        "dashscope": {
            "enabled": config.dashscope.enabled,
            "api_key_env": config.dashscope.api_key_env,
            "base_url": config.dashscope.base_url,
            "model": config.dashscope.model,
            "system_prompt": config.dashscope.system_prompt,
            "timeout_seconds": config.dashscope.timeout_seconds,
        },
        "injection": {
            "clipboard_command": config.injection.clipboard_command or [],
            "paste_command": config.injection.paste_command or [],
            "auto_deliver": config.injection.auto_deliver,
        },
    }


def load_config(config_path: str | Path | None = None) -> AppConfig:
    env_file = os.environ.get("VTT_APP_ENV_FILE")
    if env_file:
        _load_env_file(_expand_path(env_file))
    else:
        _load_env_file(WORKSPACE_ROOT / ".env.local")

    config = default_config()
    raw = _serialize_defaults(config)

    selected_path: str | Path | None = config_path or os.environ.get("VTT_APP_CONFIG")
    if selected_path:
        with _expand_path(str(selected_path)).open("r", encoding="utf-8") as handle:
            user_config = json.load(handle)
        raw = _merge_dict(raw, user_config)

    raw = _apply_env_overrides(raw)

    return AppConfig(
        socket_path=_expand_path(raw["socket_path"]),
        runtime_dir=_expand_path(raw["runtime_dir"]),
        recording=RecordingConfig(**raw["recording"]),
        whisper=WhisperConfig(
            binary_path=_expand_path(raw["whisper"]["binary_path"]),
            model_path=_expand_path(raw["whisper"]["model_path"]),
            threads=raw["whisper"]["threads"],
            translate_to_english=raw["whisper"]["translate_to_english"],
            use_gpu=raw["whisper"]["use_gpu"],
            flash_attention=raw["whisper"]["flash_attention"],
        ),
        dashscope=DashScopeConfig(**raw["dashscope"]),
        injection=InjectionConfig(
            clipboard_command=raw["injection"].get("clipboard_command") or [],
            paste_command=raw["injection"].get("paste_command") or [],
            auto_deliver=raw["injection"].get("auto_deliver", False),
        ),
    )