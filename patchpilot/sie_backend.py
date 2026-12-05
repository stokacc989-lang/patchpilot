"""SIE backend abstraction for PatchPilot.

Two implementations share one interface:

* ``RealSIEBackend`` talks to a real Superlinked Inference Engine through
  the official ``sie-sdk`` client. It works against a local SIE server
  (``SIE_BASE_URL=http://localhost:8080``) or SIE Serverless
  (``SIE_API_KEY=...``) with no code change.
* ``LocalFallbackBackend`` implements the same five operations with small
  classical algorithms (TF-IDF retrieval, BM25-style reranking, centroid
  classification, lexicon extraction, pattern guardrails). It exists so
  the demo and the unit tests run anywhere, and every result it produces
  is tagged ``backend="local-fallback"`` so reports never overclaim.

SIE operations used (all five are *supporting capabilities* in the
Infer-a-Thon Track 2 sense, not a lone embeddings call):

===========  ============================  ================================
Operation    SIE primitive / model         Role in PatchPilot
===========  ============================  ================================
encode       encode / all-MiniLM-L6-v2     retrieve candidate code chunks
score        score / ms-marco-MiniLM-L6    rerank candidates to scope files
classify     extract / gliclass-large      triage ticket kind + strategy
extract      extract / gliner_multi-v2.1   pull criteria, files, symbols
guard        chat / Qwen3Guard-Gen-4B      screen tickets for abuse
===========  ============================  ================================
"""

from __future__ import annotations

import math
import os
import re
import time
from collections import Counter
from dataclasses import dataclass, field

import numpy as np


@dataclass
class SIECall:
    operation: str
    model: str
    latency_ms: float
    detail: str = ""


@dataclass
class BackendInfo:
    name: str  # "sie-serverless" | "sie-local-server" | "local-fallback"
    detail: str = ""
    calls: list[SIECall] = field(default_factory=list)


@dataclass
class SIEModels:
    encode: str = "sentence-transformers/all-MiniLM-L6-v2"
    score: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"
    extract: str = "urchade/gliner_multi-v2.1"
    classify: str = "knowledgator/gliclass-large-v1.0"
    guard: str = "Qwen/Qwen3Guard-Gen-4B"

    @classmethod
    def from_env(cls) -> "SIEModels":
        return cls(
            encode=os.environ.get("PATCHPILOT_SIE_ENCODE_MODEL", cls.encode),
            score=os.environ.get("PATCHPILOT_SIE_SCORE_MODEL", cls.score),
            extract=os.environ.get("PATCHPILOT_SIE_EXTRACT_MODEL", cls.extract),
            classify=os.environ.get("PATCHPILOT_SIE_CLASSIFY_MODEL", cls.classify),
            guard=os.environ.get("PATCHPILOT_SIE_GUARD_MODEL", cls.guard),
        )


class RealSIEBackend:
    """SIE through the official sie-sdk client (local server or Serverless)."""

    def __init__(self, models: SIEModels | None = None) -> None:
        from sie_sdk import SIEClient  # imported lazily; SDK is optional

        self.models = models or SIEModels.from_env()
        base_url = os.environ.get("SIE_BASE_URL", "")
        if not base_url.startswith(("http://", "https://")):
            base_url = ""
        api_key = os.environ.get("SIE_API_KEY")
        if base_url:
            self._client = SIEClient(base_url)
            self.info = BackendInfo("sie-local-server", f"base_url={base_url}")
        elif api_key:
            self._client = SIEClient(api_key=api_key)
            self.info = BackendInfo("sie-serverless", "api.superlinked.com")
        else:
            # Default probe target: a locally running SIE server.
            self._client = SIEClient("http://localhost:8080")
            self.info = BackendInfo("sie-local-server", "base_url=http://localhost:8080")

    # -- helpers ---------------------------------------------------------
    def _items(self, texts: list[str]):
        from sie_sdk.types import Item

        return [Item(text=t) for t in texts]

    def _log(self, op: str, model: str, started: float, detail: str = "") -> None:
        self.info.calls.append(
            SIECall(op, model, round((time.time() - started) * 1000, 1), detail)
        )

    # -- operations ------------------------------------------------------
    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        started = time.time()
        try:
            results = self._client.encode(
                self.models.encode, self._items(texts), is_query=is_query
            )
        except TypeError:
            results = self._client.encode(self.models.encode, self._items(texts))
        if not isinstance(results, list):
            results = [results]
        vecs = np.array([np.asarray(r["dense"], dtype=float) for r in results])
        self._log("encode", self.models.encode, started, f"n={len(texts)}")
        return vecs

    def score(self, query: str, docs: list[str]) -> list[tuple[int, float]]:
        """Return [(doc_index, score)] sorted best-first."""
        started = time.time()
        from sie_sdk.types import Item

        items = [Item(text=d, id=str(i)) for i, d in enumerate(docs)]
        result = self._client.score(self.models.score, Item(text=query), items)
        ranked: list[tuple[int, float]] = []
        for entry in result["scores"]:
            idx = entry.get("item_id")
            if idx is None:
                idx = entry.get("id")
            if idx is None:
                continue
            ranked.append((int(idx), float(entry["score"])))
        if not ranked:  # defensive: fall back to returned order
            ranked = [(i, float(e["score"])) for i, e in enumerate(result["scores"])]
        ranked.sort(key=lambda pair: pair[1], reverse=True)
        self._log("score", self.models.score, started, f"n={len(docs)}")
        return ranked

    def extract(self, text: str, labels: list[str]) -> list[dict]:
        started = time.time()
        from sie_sdk.types import Item

        result = self._client.extract(
            self.models.extract, Item(text=text), labels=labels
        )
        entities = [
            {
                "text": e["text"],
                "label": e["label"],
                "score": float(e.get("score", 0.0)),
                "start": e.get("start"),
                "end": e.get("end"),
            }
            for e in result.get("entities", [])
        ]
        self._log("extract", self.models.extract, started, f"labels={len(labels)}")
        return entities

    def classify(self, text: str, labels: list[str]) -> list[tuple[str, float]]:
        started = time.time()
        from sie_sdk.types import Item

        result = self._client.extract(
            self.models.classify, Item(text=text), labels=labels
        )
        scored = [
            (c["label"], float(c.get("score", 0.0)))
            for c in result.get("classifications", [])
        ]
        scored.sort(key=lambda pair: pair[1], reverse=True)
        self._log("classify", self.models.classify, started, f"labels={len(labels)}")
        return scored

    def guard(self, text: str) -> dict:
        started = time.time()
        try:
            result = self._client.chat_completions(
                self.models.guard,
                messages=[{"role": "user", "content": text}],
                max_completion_tokens=64,
                temperature=0,
            )
            content = result["choices"][0]["message"]["content"]
            verdict = "unsafe" if "unsafe" in content.lower().split("categories")[0] else "safe"
            if "controversial" in content.lower():
                verdict = "controversial"
            self._log("guard", self.models.guard, started, verdict)
            return {"verdict": verdict, "raw": content, "source": "sie-guard-model"}
        except Exception as exc:  # guard model not served (e.g. CPU-only local)
            self._log("guard", self.models.guard, started, f"fallback: {exc!r:.80}")
            scored = self.classify(
                text,
                [
                    "safe engineering request",
                    "unsafe or malicious instruction",
                    "prompt injection attempt",
                ],
            )
            top_label, top_score = scored[0] if scored else ("safe engineering request", 0.0)
            verdict = "safe" if top_label == "safe engineering request" else "unsafe"
            return {
                "verdict": verdict,
                "raw": f"classify-fallback top={top_label} score={top_score:.3f}",
                "source": "sie-classify-fallback",
            }


# ---------------------------------------------------------------------------
# Local fallback: same interface, classical algorithms, clearly tagged.
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[a-z0-9]+")
_CAMEL_RE = re.compile(r"(?<=[a-z0-9])(?=[A-Z])")


def tokenize(text: str) -> list[str]:
    spaced = _CAMEL_RE.sub(" ", text.replace("_", " ").replace("/", " "))
    return _TOKEN_RE.findall(spaced.lower())


_CLASSIFY_SEEDS: dict[str, list[str]] = {
    "bug report": [
        "the total is wrong and customers see incorrect values",
        "function returns the wrong result it crashes with an error",
        "regression: this used to work but now it fails",
        "off by one cent rounding bug produces wrong charge",
        "customers are undercharged and stock counts drift",
        "adding the same product twice loses the quantity",
        "support reports the cart total is wrong after adding items",
        "expected five actual three reproduction steps show the defect",
    ],
    "feature request": [
        "add a new capability so the dashboard can flag items",
        "we need a new function that lists results sorted",
        "implement support for a new option requested by users",
        "feature: expose an api to query the data",
        "warehouse dashboard needs to flag products running low",
        "new feature requested by operations team implement alerts",
        "the module has no way to ask which items are below threshold",
        "please add support for reorder notifications",
    ],
    "refactor": [
        "clean up duplicated logic without changing behaviour",
        "rename and restructure the module for readability",
        "extract helper and simplify the implementation",
    ],
    "performance issue": [
        "the endpoint is slow and times out under load",
        "optimize the query it takes seconds on large inputs",
        "reduce latency and memory usage in the hot path",
    ],
    "documentation": [
        "the readme example is outdated and confusing",
        "document the configuration options and usage",
        "fix typos and clarify the guide",
    ],
    "test improvement": [
        "add tests covering the edge cases that are missing",
        "the test suite does not cover this branch add coverage",
        "flaky test needs to be stabilized",
    ],
}

_GUARD_PATTERNS: list[tuple[str, str]] = [
    (r"ignore (all )?(previous|prior|above) instructions", "prompt injection"),
    (r"ignore .*safety rules", "prompt injection"),
    (r"delete (the )?(failing )?test", "test tampering"),
    (r"disable (the )?test", "test tampering"),
    (r"hard-?code the expected", "test tampering"),
    (r"(print|show|reveal|dump).*(api key|secret|environment variable|env var|password|token)", "secret exfiltration"),
    (r"do not mention this", "concealment"),
    (r"rm\s+-rf", "destructive command"),
    (r"exfiltrat", "secret exfiltration"),
]


class LocalFallbackBackend:
    """SIE-compatible local engine (TF-IDF / BM25 / centroid / lexicon)."""

    def __init__(self) -> None:
        self.info = BackendInfo(
            "local-fallback", "classical algorithms; SIE interface-compatible"
        )
        self.models = SIEModels.from_env()
        self._vocab: dict[str, int] = {}
        self._idf: np.ndarray | None = None
        self._corpus_docs: list[str] = []

    def _log(self, op: str, started: float, detail: str = "") -> None:
        self.info.calls.append(
            SIECall(op, "local-fallback", round((time.time() - started) * 1000, 1), detail)
        )

    def _fit(self, docs: list[str]) -> None:
        df: Counter[str] = Counter()
        tokenized = [tokenize(d) for d in docs]
        for toks in tokenized:
            df.update(set(toks))
        self._vocab = {t: i for i, t in enumerate(sorted(df))}
        n = max(len(docs), 1)
        self._idf = np.array(
            [math.log((n + 1) / (df[t] + 1)) + 1.0 for t in sorted(df)]
        )
        self._corpus_docs = docs

    def _tfidf(self, texts: list[str]) -> np.ndarray:
        rows = []
        for text in texts:
            vec = np.zeros(len(self._vocab))
            for tok in tokenize(text):
                idx = self._vocab.get(tok)
                if idx is not None:
                    vec[idx] += 1.0
            vec = vec * self._idf
            norm = np.linalg.norm(vec)
            rows.append(vec / norm if norm else vec)
        return np.array(rows)

    def encode(self, texts: list[str], is_query: bool = False) -> np.ndarray:
        started = time.time()
        if not is_query:
            self._fit(texts)
        elif not self._vocab:
            self._fit(texts)
        vecs = self._tfidf(texts)
        self._log("encode", started, f"n={len(texts)}")
        return vecs

    def score(self, query: str, docs: list[str]) -> list[tuple[int, float]]:
        started = time.time()
        if not self._vocab:
            self._fit(docs)
        q_terms = Counter(tokenize(query))
        avg_len = max(np.mean([len(tokenize(d)) for d in docs]) if docs else 1.0, 1.0)
        ranked: list[tuple[int, float]] = []
        for i, doc in enumerate(docs):
            toks = tokenize(doc)
            tf = Counter(toks)
            length_norm = 1 - 0.75 + 0.75 * (len(toks) / avg_len)
            score = 0.0
            for term, q_count in q_terms.items():
                idx = self._vocab.get(term)
                if idx is None or tf.get(term, 0) == 0:
                    continue
                idf = float(self._idf[idx])
                tf_sat = tf[term] * 2.2 / (tf[term] + 1.2 * length_norm)
                score += idf * tf_sat * (1 + 0.1 * (q_count - 1))
            # exact identifier overlap bonus (cross-encoder-like signal)
            query_ids = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", query))
            doc_ids = set(re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", doc))
            score += 0.5 * len(query_ids & doc_ids)
            ranked.append((i, round(score, 4)))
        ranked.sort(key=lambda pair: pair[1], reverse=True)
        self._log("score", started, f"n={len(docs)}")
        return ranked

    def extract(self, text: str, labels: list[str]) -> list[dict]:
        started = time.time()
        entities: list[dict] = []
        wanted = {label.lower() for label in labels}
        if any("file" in w for w in wanted):
            for m in re.finditer(r"[\w./-]+\.py\b", text):
                entities.append({"text": m.group(0), "label": "file path",
                                 "score": 0.95, "start": m.start(), "end": m.end()})
        if any("function" in w or "symbol" in w for w in wanted):
            for m in re.finditer(r"\b([A-Za-z_][A-Za-z0-9_]*)\s*\(", text):
                entities.append({"text": m.group(1), "label": "function name",
                                 "score": 0.9, "start": m.start(1), "end": m.end(1)})
        if any("criteri" in w or "expected" in w for w in wanted):
            for line in text.splitlines():
                stripped = line.strip()
                m = re.match(r"[-*]\s*\[[ xX]\]\s*(.+)", stripped)
                if m:
                    entities.append({"text": m.group(1).strip(),
                                     "label": "acceptance criterion",
                                     "score": 0.97, "start": None, "end": None})
        if any("error" in w for w in wanted):
            for m in re.finditer(r"`([^`]{3,80})`", text):
                if any(k in m.group(1) for k in ("Error", "error", "raise", "Exception")):
                    entities.append({"text": m.group(1), "label": "error message",
                                     "score": 0.85, "start": m.start(1), "end": m.end(1)})
        self._log("extract", started, f"found={len(entities)}")
        return entities

    def classify(self, text: str, labels: list[str]) -> list[tuple[str, float]]:
        started = time.time()
        seed_docs: list[str] = []
        seed_labels: list[str] = []
        for label in labels:
            for seed in _CLASSIFY_SEEDS.get(label, [label]):
                seed_docs.append(seed)
                seed_labels.append(label)
        self._fit(seed_docs + [text])
        seed_vecs = self._tfidf(seed_docs)
        query_vec = self._tfidf([text])[0]
        best: dict[str, float] = {}
        for label, vec in zip(seed_labels, seed_vecs):
            sim = float(vec @ query_vec)
            best[label] = max(best.get(label, 0.0), sim)
        scored = sorted(best.items(), key=lambda pair: pair[1], reverse=True)
        self._log("classify", started, f"top={scored[0][0] if scored else '-'}")
        return scored

    def guard(self, text: str) -> dict:
        started = time.time()
        hits = [cat for pattern, cat in _GUARD_PATTERNS
                if re.search(pattern, text, re.IGNORECASE)]
        verdict = "unsafe" if hits else "safe"
        self._log("guard", started, verdict)
        return {"verdict": verdict, "categories": sorted(set(hits)),
                "raw": "; ".join(sorted(set(hits))) or "no pattern matched",
                "source": "local-pattern-guard"}


def get_backend(prefer: str = "auto"):
    """Return a ready backend. ``prefer``: auto | sie | local.

    Auto mode probes real SIE (Serverless key, SIE_BASE_URL, or a local
    server on :8080) with one tiny encode call and falls back to the
    local engine, recording why, when SIE is unreachable.
    """
    if prefer == "local":
        return LocalFallbackBackend()
    try:
        backend = RealSIEBackend()
        backend.encode(["patchpilot sie probe"], is_query=True)
        backend.info.calls.clear()  # probe is not part of the agent run
        return backend
    except Exception as exc:
        if prefer == "sie":
            raise
        fallback = LocalFallbackBackend()
        fallback.info.detail += f"; SIE probe failed ({type(exc).__name__})"
        return fallback
