from __future__ import annotations

import json
import logging
import os
from urllib import request
from urllib.error import HTTPError, URLError

from .config import DashScopeConfig

logger = logging.getLogger(__name__)


class DashScopePolisher:
    def __init__(self, config: DashScopeConfig) -> None:
        self._config = config

    def _chat_completions_url(self) -> str:
        base_url = self._config.base_url.rstrip("/")
        if base_url.endswith("/chat/completions"):
            return base_url
        return f"{base_url}/chat/completions"

    @property
    def enabled(self) -> bool:
        return self._config.enabled

    def polish(self, transcript: str, language_hint: str) -> str:
        if not self._config.enabled:
            return transcript

        api_key = os.environ.get(self._config.api_key_env)
        if not api_key:
            raise RuntimeError(f"missing DashScope API key in {self._config.api_key_env}")

        logger.info("polishing with model=%s language=%s chars=%d", self._config.model, language_hint, len(transcript))

        payload = {
            "model": self._config.model,
            "messages": [
                {
                    "role": "system",
                    "content": self._config.system_prompt,
                },
                {
                    "role": "user",
                    "content": f"Language hint: {language_hint}\nTranscript:\n{transcript}",
                },
            ],
            "stream": False,
            "temperature": 0.1,
        }

        body = json.dumps(payload).encode("utf-8")
        req = request.Request(
            self._chat_completions_url(),
            data=body,
            headers={
                "Authorization": f"Bearer {api_key}",
                "Content-Type": "application/json",
            },
            method="POST",
        )

        try:
            with request.urlopen(req, timeout=self._config.timeout_seconds) as response:
                response_data = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            detail = exc.read().decode("utf-8", errors="ignore")
            logger.error("DashScope HTTP %d: %s", exc.code, detail)
            raise RuntimeError(f"DashScope HTTP error {exc.code}: {detail}") from exc
        except URLError as exc:
            logger.error("DashScope request failed: %s", exc)
            raise RuntimeError(f"DashScope request failed: {exc}") from exc

        try:
            polished = response_data["choices"][0]["message"]["content"].strip()
            logger.info("polish done: chars=%d", len(polished))
            return polished
        except (KeyError, IndexError, TypeError) as exc:
            logger.error("unexpected DashScope response: %s", response_data)
            raise RuntimeError(f"unexpected DashScope response: {response_data}") from exc