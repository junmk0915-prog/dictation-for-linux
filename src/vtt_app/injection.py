from __future__ import annotations

from dataclasses import asdict, dataclass
import logging
import os
import shutil
import subprocess
from typing import Iterable

from .config import InjectionConfig

logger = logging.getLogger(__name__)


@dataclass(slots=True)
class DeliveryResult:
    delivered: bool
    clipboard_set: bool
    message: str
    clipboard_command: list[str] | None = None
    paste_command: list[str] | None = None

    def to_dict(self) -> dict[str, bool | str]:
        return asdict(self)


class TextInjector:
    def __init__(self, config: InjectionConfig) -> None:
        self._config = config

    def _command_is_available(self, command: list[str] | None) -> bool:
        return bool(command) and shutil.which(command[0]) is not None

    def _is_wayland(self) -> bool:
        return os.environ.get("XDG_SESSION_TYPE") == "wayland" or bool(os.environ.get("WAYLAND_DISPLAY"))

    def _resolve_clipboard_command(self) -> list[str] | None:
        if self._command_is_available(self._config.clipboard_command):
            return self._config.clipboard_command

        candidates = [
            ["wl-copy"],
            ["xclip", "-selection", "clipboard", "-in"],
            ["xsel", "--clipboard", "--input"],
        ]
        for candidate in candidates:
            if shutil.which(candidate[0]):
                return candidate
        return None

    def _resolve_paste_commands(self) -> list[list[str]]:
        commands: list[list[str]] = []

        if self._command_is_available(self._config.paste_command):
            commands.append(self._config.paste_command)

        if shutil.which("wtype"):
            commands.append(["wtype", "-M", "ctrl", "-k", "v", "-m", "ctrl"])

        if shutil.which("ydotool"):
            commands.append(["ydotool", "key", "ctrl+v"])

        if shutil.which("xdotool") and not self._is_wayland():
            commands.append(["xdotool", "key", "ctrl+v"])

        deduped: list[list[str]] = []
        seen: set[tuple[str, ...]] = set()
        for command in commands:
            key = tuple(command)
            if key not in seen:
                seen.add(key)
                deduped.append(command)
        return deduped

    def _run_command(self, command: list[str], *, input_text: str | None = None, timeout_seconds: float = 3.0) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            command,
            input=input_text,
            text=True,
            capture_output=True,
            check=False,
            timeout=timeout_seconds,
        )

    def _run_clipboard_command(self, command: list[str], text: str) -> subprocess.CompletedProcess[str]:
        if command and command[0] == "wl-copy":
            process = subprocess.Popen(
                command,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                text=True,
                start_new_session=True,
            )
            try:
                _, stderr_output = process.communicate(text, timeout=0.5)
            except subprocess.TimeoutExpired:
                # wl-copy can remain alive to own the clipboard. If it survives the
                # initial write window, treat that as success.
                return subprocess.CompletedProcess(command, 0, "", "")

            return subprocess.CompletedProcess(command, process.returncode, "", stderr_output)

        return self._run_command(command, input_text=text, timeout_seconds=3.0)

    def _paste_failure_should_continue(self, stderr_output: str) -> bool:
        markers = (
            "Compositor does not support the virtual keyboard protocol",
            "No such file or directory",
            "No connection to ydotoold",
            "failed to create virtual device",
        )
        return any(marker in stderr_output for marker in markers)

    def _missing_clipboard_message(self) -> str:
        if self._config.clipboard_command and not self._command_is_available(self._config.clipboard_command):
            return f"configured clipboard helper is missing: {self._config.clipboard_command[0]}"
        if self._is_wayland():
            return "no clipboard helper found; install wl-clipboard so wl-copy is available"
        return "no clipboard helper found; install xclip or xsel"

    def _missing_paste_message(self) -> str:
        if self._config.paste_command and not self._command_is_available(self._config.paste_command):
            return f"configured paste helper is missing: {self._config.paste_command[0]}"
        if self._is_wayland():
            return "clipboard updated; no working paste helper found. On GNOME Wayland, install and configure ydotool, or paste manually"
        return "clipboard updated; no paste helper found. Install xdotool, or paste manually"

    def deliver(self, text: str) -> DeliveryResult:
        clipboard_command = self._resolve_clipboard_command()
        paste_commands = self._resolve_paste_commands()

        if not clipboard_command:
            logger.warning("delivery skipped: %s", self._missing_clipboard_message())
            return DeliveryResult(
                delivered=False,
                clipboard_set=False,
                message=self._missing_clipboard_message(),
            )

        try:
            clipboard_result = self._run_clipboard_command(clipboard_command, text)
        except subprocess.TimeoutExpired:
            return DeliveryResult(
                delivered=False,
                clipboard_set=False,
                message="clipboard helper timed out",
                clipboard_command=clipboard_command,
            )

        if clipboard_result.returncode != 0:
            logger.warning("clipboard command failed: %s", clipboard_result.stderr.strip())
            return DeliveryResult(
                delivered=False,
                clipboard_set=False,
                message=clipboard_result.stderr.strip() or "clipboard command failed",
                clipboard_command=clipboard_command,
            )

        logger.debug("clipboard set via %s", clipboard_command[0])

        if not paste_commands:
            return DeliveryResult(
                delivered=False,
                clipboard_set=True,
                message=self._missing_paste_message(),
                clipboard_command=clipboard_command,
            )

        last_failure_message = self._missing_paste_message()
        last_paste_command: list[str] | None = None

        for paste_command in paste_commands:
            last_paste_command = paste_command
            try:
                paste_result = self._run_command(paste_command, timeout_seconds=2.0)
            except subprocess.TimeoutExpired:
                last_failure_message = f"paste helper timed out: {paste_command[0]}"
                continue

            if paste_result.returncode == 0:
                logger.info("delivered via clipboard=%s paste=%s", clipboard_command[0], paste_command[0])
                return DeliveryResult(
                    delivered=True,
                    clipboard_set=True,
                    message="clipboard updated and paste command executed",
                    clipboard_command=clipboard_command,
                    paste_command=paste_command,
                )

            stderr_output = paste_result.stderr.strip() or paste_result.stdout.strip() or "paste command failed"
            last_failure_message = stderr_output
            logger.debug("paste attempt %s failed: %s", paste_command[0], stderr_output)
            if not self._paste_failure_should_continue(stderr_output):
                break

        logger.warning("delivery failed: clipboard set but paste unsuccessful: %s", last_failure_message)

        return DeliveryResult(
            delivered=False,
            clipboard_set=True,
            message=last_failure_message,
            clipboard_command=clipboard_command,
            paste_command=last_paste_command,
        )