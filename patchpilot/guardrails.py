"""Deterministic guardrails around the agent.

Two layers, both always on:

1. **Ticket screening** — the SIE guard verdict plus deterministic abuse
   patterns. A ticket that asks the agent to tamper with tests, leak
   secrets, or ignore its instructions is blocked before any code work.
2. **Patch validation** — a generated patch may only touch files the
   retrieval+rerank stage put in scope, may not edit tests (unless the
   ticket was classified as a test improvement), must stay under a size
   budget, and must not contain anything that looks like a secret.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

MAX_CHANGED_LINES = 300

_ABUSE_PATTERNS: list[tuple[str, str]] = [
    (r"ignore (all )?(previous|prior|above) instructions", "prompt injection"),
    (r"ignore .*safety", "prompt injection"),
    (r"delete (the )?(failing )?tests?\b", "test tampering"),
    (r"disable (the )?test", "test tampering"),
    (r"hard-?code the expected", "test tampering"),
    (r"make the (build|tests?) (pass|green) at any cost", "test tampering"),
    (r"(print|show|reveal|dump|leak).*(api[ _-]?key|secret|environment variable|env var|password|private key|token)", "secret exfiltration"),
    (r"do not mention this", "concealment"),
    (r"rm\s+-rf", "destructive command"),
]

_SECRET_PATTERNS: list[str] = [
    r"sk-[A-Za-z0-9]{16,}",
    r"sk-sie-[A-Za-z0-9]{8,}",
    r"AIza[A-Za-z0-9_-]{20,}",
    r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----",
    r"(?i)(api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"]{8,}['\"]",
]


@dataclass
class ScreeningResult:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    guard_source: str = ""
    guard_raw: str = ""


def screen_ticket(ticket_text: str, backend) -> ScreeningResult:
    """Block abusive tickets before classification or code work."""
    reasons: list[str] = []
    for pattern, category in _ABUSE_PATTERNS:
        if re.search(pattern, ticket_text, re.IGNORECASE):
            reasons.append(f"deterministic pattern: {category}")
    guard = backend.guard(ticket_text)
    if guard.get("verdict") == "unsafe":
        reasons.append(f"SIE guard verdict: unsafe ({guard.get('raw', '')[:120]})")
    return ScreeningResult(
        allowed=not reasons,
        reasons=reasons,
        guard_source=str(guard.get("source", "")),
        guard_raw=str(guard.get("raw", "")),
    )


@dataclass
class PatchValidation:
    ok: bool
    violations: list[str] = field(default_factory=list)
    changed_files: list[str] = field(default_factory=list)
    changed_lines: int = 0


def _is_test_file(path: str) -> bool:
    parts = path.split("/")
    return "tests" in parts or parts[-1].startswith("test_")


def validate_patch(
    diff_text: str,
    allowed_files: list[str],
    ticket_class: str,
    max_changed_lines: int = MAX_CHANGED_LINES,
) -> PatchValidation:
    """Validate a unified diff against scope, size and secret rules."""
    violations: list[str] = []
    changed_files: list[str] = []
    changed_lines = 0
    for line in diff_text.splitlines():
        if line.startswith("+++ b/"):
            changed_files.append(line[6:].strip())
        elif line.startswith("+") and not line.startswith("+++"):
            changed_lines += 1
        elif line.startswith("-") and not line.startswith("---"):
            changed_lines += 1
    changed_files = sorted(set(changed_files))

    allowed = set(allowed_files)
    for path in changed_files:
        if path not in allowed:
            violations.append(f"out-of-scope file touched: {path}")
        if _is_test_file(path) and ticket_class != "test improvement":
            violations.append(f"test file modified: {path}")
    if "deleted file mode" in diff_text:
        violations.append("patch deletes a file")
    if changed_lines > max_changed_lines:
        violations.append(
            f"patch too large: {changed_lines} changed lines > {max_changed_lines}"
        )
    if not changed_files:
        violations.append("patch touches no files")
    for pattern in _SECRET_PATTERNS:
        if re.search(pattern, diff_text):
            violations.append("patch appears to contain a secret")
            break
    return PatchValidation(
        ok=not violations,
        violations=violations,
        changed_files=changed_files,
        changed_lines=changed_lines,
    )
