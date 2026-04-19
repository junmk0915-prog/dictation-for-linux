from __future__ import annotations

import argparse
import json
import logging
import sys

from .config import load_config
from .ipc import VttSocketServer, send_request
from .service import BackendService

logger = logging.getLogger(__name__)


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vttctl")
    parser.add_argument("--config", help="Path to a JSON config file")

    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("serve", help="Run the backend daemon in the foreground")

    start_parser = subparsers.add_parser("start", help="Start a recording session")
    start_parser.add_argument("--max-seconds", type=int)

    stop_parser = subparsers.add_parser("stop", help="Stop recording and process audio")
    stop_parser.add_argument("--polish", dest="polish", action="store_true")
    stop_parser.add_argument("--no-polish", dest="polish", action="store_false")
    stop_parser.add_argument("--deliver", dest="deliver", action="store_true")
    stop_parser.add_argument("--no-deliver", dest="deliver", action="store_false")
    stop_parser.set_defaults(polish=None, deliver=None)

    status_parser = subparsers.add_parser("status", help="Inspect backend state")
    status_parser.set_defaults()

    transcribe_parser = subparsers.add_parser("transcribe", help="Transcribe an existing audio file")
    transcribe_parser.add_argument("audio_path")
    transcribe_parser.add_argument("--polish", dest="polish", action="store_true")
    transcribe_parser.add_argument("--no-polish", dest="polish", action="store_false")
    transcribe_parser.add_argument("--deliver", dest="deliver", action="store_true")
    transcribe_parser.add_argument("--no-deliver", dest="deliver", action="store_false")
    transcribe_parser.set_defaults(polish=None, deliver=None)

    return parser


def _configure_logging() -> None:
    logging.basicConfig(
        stream=sys.stderr,
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


def main() -> None:
    parser = _build_parser()
    args = parser.parse_args()
    _configure_logging()
    config = load_config(args.config)

    if args.command == "serve":
        logger.info("starting vtt-app backend (socket=%s)", config.socket_path)
        service = BackendService(config)
        with VttSocketServer(config.socket_path, service) as server:
            server.serve_forever()
        logger.info("backend stopped")
        return

    if not config.socket_path.exists():
        raise SystemExit(f"backend socket not found: {config.socket_path}")

    if args.command == "start":
        result = send_request(
            config.socket_path,
            "start_recording",
            {"max_seconds": args.max_seconds} if args.max_seconds else {},
        )
    elif args.command == "stop":
        payload: dict[str, object] = {}
        if args.polish is not None:
            payload["polish"] = args.polish
        if args.deliver is not None:
            payload["deliver"] = args.deliver
        result = send_request(config.socket_path, "stop_recording", payload)
    elif args.command == "status":
        result = send_request(config.socket_path, "status")
    elif args.command == "transcribe":
        payload = {"audio_path": args.audio_path}
        if args.polish is not None:
            payload["polish"] = args.polish
        if args.deliver is not None:
            payload["deliver"] = args.deliver
        result = send_request(config.socket_path, "transcribe_file", payload)
    else:
        raise SystemExit(f"unknown command: {args.command}")

    print(json.dumps(result, ensure_ascii=False, indent=2))