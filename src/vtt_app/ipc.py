from __future__ import annotations

import json
import logging
import os
from pathlib import Path
import socket
import socketserver

from .service import BackendService

logger = logging.getLogger(__name__)


class _RequestHandler(socketserver.StreamRequestHandler):
    def handle(self) -> None:
        raw_line = self.rfile.readline()
        if not raw_line:
            return

        try:
            request_data = json.loads(raw_line.decode("utf-8"))
            action = request_data["action"]
            payload = request_data.get("payload", {})
            logger.debug("request: action=%s payload=%s", action, payload)
            response = self.server.dispatch(action, payload)
            envelope = {"ok": True, "result": response}
        except Exception as exc:
            logger.warning("request failed: %s", exc)
            envelope = {"ok": False, "error": str(exc)}

        self.wfile.write((json.dumps(envelope) + "\n").encode("utf-8"))


class VttSocketServer(socketserver.ThreadingUnixStreamServer):
    allow_reuse_address = True

    def __init__(self, socket_path: Path, service: BackendService) -> None:
        self._service = service
        self._socket_path = socket_path
        if socket_path.exists():
            socket_path.unlink()
        super().__init__(str(socket_path), _RequestHandler)
        os.chmod(socket_path, 0o600)
        logger.info("socket server listening: %s", socket_path)

    def dispatch(self, action: str, payload: dict[str, object]) -> dict[str, object]:
        if action == "status":
            return self._service.status()
        if action == "start_recording":
            max_seconds = payload.get("max_seconds")
            return self._service.start_recording(max_seconds=max_seconds if isinstance(max_seconds, int) else None)
        if action == "stop_recording":
            polish = payload.get("polish")
            deliver = payload.get("deliver")
            return self._service.stop_recording(
                polish=polish if isinstance(polish, bool) else None,
                deliver=deliver if isinstance(deliver, bool) else None,
            )
        if action == "transcribe_file":
            audio_path = payload.get("audio_path")
            if not isinstance(audio_path, str):
                raise RuntimeError("audio_path is required")
            polish = payload.get("polish")
            deliver = payload.get("deliver")
            return self._service.transcribe_file(
                audio_path,
                polish=polish if isinstance(polish, bool) else None,
                deliver=deliver if isinstance(deliver, bool) else None,
            )
        raise RuntimeError(f"unknown action: {action}")


def send_request(socket_path: Path, action: str, payload: dict[str, object] | None = None) -> dict[str, object]:
    body = json.dumps({"action": action, "payload": payload or {}}).encode("utf-8") + b"\n"
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as client:
        try:
            client.connect(str(socket_path))
        except ConnectionRefusedError as exc:
            raise RuntimeError(
                f"backend socket exists but no daemon is accepting connections: {socket_path}"
            ) from exc
        except FileNotFoundError as exc:
            raise RuntimeError(f"backend socket not found: {socket_path}") from exc
        client.sendall(body)

        buffer = b""
        while not buffer.endswith(b"\n"):
            chunk = client.recv(8192)
            if not chunk:
                break
            buffer += chunk

    response = json.loads(buffer.decode("utf-8"))
    if not response.get("ok"):
        raise RuntimeError(str(response.get("error", "unknown socket error")))
    return response["result"]