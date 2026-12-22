"""Optional OpenAI-compatible LLM client.

SolveOnce works fully without an LLM (a deterministic policy engine composes
replies from retrieved memory / knowledge and simulated diagnostics). When
``LLM_BASE_URL``, ``LLM_API_KEY`` and ``LLM_MODEL`` are configured (Groq,
OpenRouter free models, Gemini's OpenAI-compatible endpoint, Ollama, etc.) the
resolver agent asks the model to polish the reply while preserving every
retrieved step. If the model is unavailable the deterministic reply is used.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from .config import Settings


@dataclass
class LLMResult:
    ok: bool
    text: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    model: str = ""
    error: str = ""


class LLMClient:
    def __init__(self, settings: Settings, timeout: int = 60):
        self.settings = settings
        self.timeout = timeout

    @property
    def available(self) -> bool:
        s = self.settings
        return bool(s.llm_base_url and s.llm_model and (s.llm_api_key or "localhost" in s.llm_base_url or "127.0.0.1" in s.llm_base_url))

    @property
    def model(self) -> str:
        return self.settings.llm_model or "deterministic-policy"

    def complete(self, system: str, user: str, max_tokens: int = 450) -> LLMResult:
        if not self.available:
            return LLMResult(ok=False, error="LLM not configured")
        url = self.settings.llm_base_url.rstrip("/") + "/chat/completions"
        headers = {"Content-Type": "application/json", "User-Agent": "solveonce/1.0"}
        if self.settings.llm_api_key:
            headers["Authorization"] = f"Bearer {self.settings.llm_api_key}"
        payload: dict[str, Any] = {
            "model": self.settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
        }
        try:
            resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
            if not resp.ok:
                return LLMResult(ok=False, error=f"LLM HTTP {resp.status_code}: {resp.text[:200]}", model=self.settings.llm_model)
            data = resp.json()
            text = data["choices"][0]["message"]["content"].strip()
            usage = data.get("usage") or {}
            return LLMResult(
                ok=True,
                text=text,
                input_tokens=int(usage.get("prompt_tokens") or 0),
                output_tokens=int(usage.get("completion_tokens") or 0),
                model=self.settings.llm_model,
            )
        except (requests.RequestException, KeyError, ValueError, TypeError) as exc:
            return LLMResult(ok=False, error=str(exc), model=self.settings.llm_model)
