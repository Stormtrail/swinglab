"""Optional LLM coaching — sends analysis to any OpenAI-compatible endpoint."""

from __future__ import annotations

import json
import os
import threading
from pathlib import Path
from typing import Callable
from urllib.request import Request, urlopen
from urllib.error import URLError

from .data_types import SwingAnalysis
from .prompt_builder import build_prompt

# Config file location
_CONFIG_DIR = Path.home() / ".config" / "shanktuary"
_CONFIG_FILE = _CONFIG_DIR / "coach_config.json"


def _load_config() -> dict:
    """Load LLM config from disk."""
    if _CONFIG_FILE.is_file():
        try:
            return json.loads(_CONFIG_FILE.read_text())
        except (json.JSONDecodeError, OSError):
            pass
    return {}


def save_config(base_url: str, api_key: str, model: str) -> None:
    """Save LLM config to disk."""
    _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    config = {"base_url": base_url, "api_key": api_key, "model": model}
    _CONFIG_FILE.write_text(json.dumps(config, indent=2))


class LLMCoach:
    """Optional LLM integration using OpenAI-compatible chat completions API.

    Works with any provider that speaks the /v1/chat/completions format:
    - Anthropic (via compatibility endpoint)
    - OpenAI
    - Ollama (local)
    - Groq, Together, Mistral, etc.

    Runs API calls in a background thread — never blocks the UI.
    """

    def __init__(self) -> None:
        config = _load_config()
        self._base_url = config.get("base_url", "")
        self._api_key = config.get("api_key", "") or os.environ.get("SHANKTUARY_API_KEY", "")
        self._model = config.get("model", "")
        self._thread: threading.Thread | None = None

    @property
    def is_configured(self) -> bool:
        return bool(self._base_url and self._api_key and self._model)

    @property
    def base_url(self) -> str:
        return self._base_url

    @property
    def model(self) -> str:
        return self._model

    def configure(self, base_url: str, api_key: str, model: str) -> None:
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._model = model
        save_config(base_url, api_key, model)

    def request(self, analysis: SwingAnalysis,
                gender: str = "male",
                handicap: int = 15,
                callback: Callable[[str], None] | None = None) -> None:
        """Send analysis to LLM in background thread.

        callback is called with the response text from any thread.
        """
        if not self.is_configured:
            return

        prompt = build_prompt(analysis, gender, handicap)
        self._thread = threading.Thread(
            target=self._call_api,
            args=(prompt, callback),
            daemon=True,
        )
        self._thread.start()

    def _call_api(self, prompt: str, callback: Callable[[str], None] | None) -> None:
        """Make the actual API call (runs in background thread)."""
        url = f"{self._base_url}/chat/completions"
        payload = {
            "model": self._model,
            "messages": [
                {"role": "user", "content": prompt},
            ],
            "max_tokens": 300,
            "temperature": 0.7,
        }

        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._api_key}",
        }

        try:
            req = Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers=headers,
                method="POST",
            )
            with urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode("utf-8"))

            # Extract response text (OpenAI format)
            choices = data.get("choices", [])
            if choices:
                text = choices[0].get("message", {}).get("content", "")
            else:
                text = ""

            if callback and text:
                callback(text)

        except (URLError, OSError, json.JSONDecodeError, KeyError) as e:
            if callback:
                callback(f"[Coach unavailable: {e}]")
