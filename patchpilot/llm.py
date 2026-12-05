"""LLM access for patch generation.

PatchPilot keeps generation on a frontier LLM (per the SIE design: SIE
serves the supporting models, the LLM reasons and writes code). The
default provider is Gemini through the workspace's Google AI Studio
connector helper, which runs on the free tier. Responses are cached by
prompt hash so demo runs are reproducible and re-runnable offline.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path

GEMINI_HELPER = Path.home() / "workspace/custom-connectors/custom.google-ai-studio/bin/gemini.py"
DEFAULT_MODEL = os.environ.get("PATCHPILOT_LLM_MODEL", "gemini-3.6-flash")
FALLBACK_MODEL = os.environ.get("PATCHPILOT_LLM_FALLBACK_MODEL", "gemini-flash-latest")


class LLMError(RuntimeError):
    pass


class GeminiLLM:
    """Gemini via the Google AI Studio connector helper, with a disk cache."""

    def __init__(self, cache_dir: Path | None = None, offline: bool = False) -> None:
        self.cache_dir = cache_dir
        self.offline = offline
        self.calls: list[dict] = []
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def _cache_path(self, model: str, prompt: str) -> Path | None:
        if not self.cache_dir:
            return None
        digest = hashlib.sha256(f"{model}\n{prompt}".encode()).hexdigest()[:24]
        return self.cache_dir / f"{digest}.json"

    def generate(self, prompt: str, max_tokens: int = 8192) -> str:
        last_error: Exception | None = None
        # The VM egress proxy is slow and occasionally stalls TLS reads;
        # retry each model a few times with backoff before giving up.
        attempts = [(DEFAULT_MODEL, 0), (DEFAULT_MODEL, 15),
                    (FALLBACK_MODEL, 30), (DEFAULT_MODEL, 45)]
        for model, backoff_s in attempts:
            if backoff_s:
                time.sleep(backoff_s)
            cache_path = self._cache_path(model, prompt)
            if cache_path and cache_path.exists():
                data = json.loads(cache_path.read_text())
                self.calls.append({"model": model, "cached": True})
                return data["text"]
            if self.offline:
                continue
            started = time.time()
            try:
                proc = subprocess.run(
                    [sys.executable, str(GEMINI_HELPER), "generate",
                     "--model", model, "--prompt", prompt,
                     "--max-tokens", str(max_tokens)],
                    capture_output=True, text=True, timeout=600,
                )
                if proc.returncode != 0:
                    raise LLMError(f"helper rc={proc.returncode}: {proc.stderr[-300:]}")
                payload = json.loads(proc.stdout)
                if "text" not in payload:
                    raise LLMError(f"helper error payload: {str(payload)[:300]}")
                text = payload["text"]
                if not text.strip():
                    raise LLMError("empty LLM reply")
                self.calls.append({
                    "model": model, "cached": False,
                    "latency_s": round(time.time() - started, 1),
                    "usage": payload.get("usageMetadata", {}),
                })
                if cache_path:
                    cache_path.write_text(json.dumps(
                        {"model": model, "text": text}, indent=1))
                return text
            except Exception as exc:  # retry / fall back to the next model
                last_error = exc
        raise LLMError(f"all LLM models failed: {last_error!r}")


class ScriptedLLM:
    """Deterministic LLM double for unit tests: returns queued responses."""

    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls: list[dict] = []

    def generate(self, prompt: str, max_tokens: int = 4096) -> str:
        self.calls.append({"model": "scripted", "cached": False})
        if not self._responses:
            raise LLMError("scripted LLM ran out of responses")
        return self._responses.pop(0)
