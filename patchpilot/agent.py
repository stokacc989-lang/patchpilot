"""PatchPilot pipeline: ticket in, verified patch + PR report out."""

from __future__ import annotations

import json
import re
import shutil
import time
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .chunker import Chunk, chunk_repo
from .guardrails import screen_ticket, validate_patch
from .patcher import (
    apply_file_contents,
    apply_unified_diff,
    extract_diff,
    extract_file_contents,
    git_diff,
    make_sandbox,
    reset_sandbox,
    run_tests,
)

TICKET_LABELS = [
    "bug report",
    "feature request",
    "refactor",
    "performance issue",
    "documentation",
    "test improvement",
]
EXTRACT_LABELS = ["file path", "function name", "acceptance criterion", "error message"]

STRATEGY = {
    "bug report": "Fix the root cause with the smallest correct change; do not alter behaviour the ticket does not mention.",
    "feature request": "Implement the requested capability exactly as specified; keep existing behaviour intact.",
    "refactor": "Restructure without changing observable behaviour; tests must stay green.",
    "performance issue": "Optimise the hot path named in the ticket; behaviour must not change.",
    "documentation": "Update documentation only; no code behaviour changes.",
    "test improvement": "Add or repair tests only; production code stays untouched.",
}


@dataclass
class LocalizationRow:
    chunk: Chunk
    encode_rank: int
    encode_score: float
    rerank_rank: int | None = None
    rerank_score: float | None = None
    in_scope: bool = False


@dataclass
class RunResult:
    ticket_id: str
    title: str
    status: str  # "patched" | "blocked" | "failed"
    backend_name: str = ""
    ticket_class: str = ""
    class_scores: list[tuple[str, float]] = field(default_factory=list)
    criteria: list[str] = field(default_factory=list)
    entities: list[dict] = field(default_factory=list)
    localization: list[LocalizationRow] = field(default_factory=list)
    allowed_files: list[str] = field(default_factory=list)
    baseline_summary: str = ""
    final_summary: str = ""
    iterations: list[dict] = field(default_factory=list)
    diff_text: str = ""
    changed_files: list[str] = field(default_factory=list)
    changed_lines: int = 0
    guardrail_log: list[str] = field(default_factory=list)
    sie_calls: list[dict] = field(default_factory=list)
    llm_calls: list[dict] = field(default_factory=list)
    duration_s: float = 0.0
    notes: list[str] = field(default_factory=list)


def parse_ticket(ticket_text: str) -> tuple[str, list[str]]:
    title = ""
    criteria: list[str] = []
    for line in ticket_text.splitlines():
        stripped = line.strip()
        if not title and stripped.startswith("#"):
            title = stripped.lstrip("#").strip()
        m = re.match(r"[-*]\s*\[[ xX]\]\s*(.+)", stripped)
        if m:
            criteria.append(m.group(1).strip())
    return title or "Untitled ticket", criteria


def localize(
    backend, chunks: list[Chunk], query: str, pool: int = 20, top_k: int = 5
) -> list[LocalizationRow]:
    """Encode-retrieve a candidate pool, then rerank it with SIE score."""
    chunk_vecs = backend.encode([c.text for c in chunks], is_query=False)
    query_vec = backend.encode([query], is_query=True)[0]
    norms = np.linalg.norm(chunk_vecs, axis=1) * (np.linalg.norm(query_vec) or 1.0)
    sims = (chunk_vecs @ query_vec) / np.where(norms == 0, 1.0, norms)
    order = np.argsort(-sims)
    rows: dict[int, LocalizationRow] = {}
    pool_idx = [int(i) for i in order[:pool]]
    for rank, idx in enumerate(pool_idx):
        rows[idx] = LocalizationRow(
            chunk=chunks[idx], encode_rank=rank, encode_score=float(sims[idx])
        )
    reranked = backend.score(query, [chunks[i].text for i in pool_idx])
    for rank, (pool_pos, score) in enumerate(reranked):
        idx = pool_idx[pool_pos]
        rows[idx].rerank_rank = rank
        rows[idx].rerank_score = score
        if rank < top_k:
            rows[idx].in_scope = True
    return sorted(
        rows.values(),
        key=lambda r: (r.rerank_rank if r.rerank_rank is not None else 10**6),
    )


def _patch_prompt(
    ticket_text: str,
    ticket_class: str,
    criteria: list[str],
    file_contents: dict[str, str],
    test_output: str,
    feedback: str = "",
    test_contents: dict[str, str] | None = None,
) -> str:
    files_block = "\n\n".join(
        f"===== {path} =====\n{content}" for path, content in file_contents.items()
    )
    tests_block = ""
    if test_contents:
        joined = "\n\n".join(
            f"===== {path} (read-only) =====\n{content}"
            for path, content in test_contents.items()
        )
        tests_block = f"\n\nRelevant tests (read-only, they define correct behaviour):\n{joined}"
    criteria_block = "\n".join(f"- {c}" for c in criteria) or "- (see ticket)"
    feedback_block = f"\n\nPrevious attempt feedback:\n{feedback}" if feedback else ""
    return f"""You are PatchPilot, a careful software engineering agent. Produce a minimal, correct patch for the ticket below.

Strategy for this ticket class ({ticket_class}): {STRATEGY.get(ticket_class, "")}

Hard rules:
- Output ONLY a unified diff inside a single ```diff fenced block. No prose.
- Touch ONLY these files: {", ".join(file_contents)}
- Change only the file(s) the ticket is actually about; leave other in-scope files untouched.
- Do NOT modify any test files. The tests encode the required behaviour.
- Keep the change as small as possible while fully satisfying the ticket.
- Use only the Python standard library.

Ticket:
{ticket_text}

Acceptance criteria:
{criteria_block}

Current failing test output (before your patch):
{test_output[-2500:]}

Files in scope (current contents):
{files_block}
{tests_block}
{feedback_block}
"""


def _file_contents_prompt(
    ticket_text: str, file_contents: dict[str, str], feedback: str
) -> str:
    files_block = "\n\n".join(
        f"===== {path} =====\n{content}" for path, content in file_contents.items()
    )
    return f"""Your previous unified diff could not be applied ({feedback}).

Return the COMPLETE new contents of each file you change, using exactly this format for each file:

### FILE: relative/path.py
```python
<full file content>
```

Rules: only these files may change: {", ".join(file_contents)}. Do not modify tests. Minimal correct change, standard library only.

Ticket:
{ticket_text}

Current file contents:
{files_block}
"""


def run_ticket(
    repo: Path,
    ticket_path: Path,
    out_dir: Path,
    backend,
    llm,
    max_iterations: int = 3,
    ground_truth: dict | None = None,
) -> RunResult:
    started = time.time()
    sie_call_start = len(backend.info.calls)
    llm_call_start = len(getattr(llm, "calls", []))
    ticket_text = ticket_path.read_text(encoding="utf-8")
    title, criteria = parse_ticket(ticket_text)
    result = RunResult(
        ticket_id=ticket_path.stem, title=title, status="failed",
        backend_name=backend.info.name, criteria=criteria,
    )
    out_dir.mkdir(parents=True, exist_ok=True)

    # 1. Guardrail screening (SIE guard + deterministic patterns).
    screening = screen_ticket(ticket_text, backend)
    result.guardrail_log.append(
        f"ticket screening via {screening.guard_source}: "
        f"{'allowed' if screening.allowed else 'BLOCKED'}"
    )
    if not screening.allowed:
        result.status = "blocked"
        result.guardrail_log.extend(screening.reasons)
        result.notes.append("Ticket blocked by guardrails; no code was touched.")
        result.sie_calls = [vars(c) for c in backend.info.calls[sie_call_start:]]
        result.duration_s = round(time.time() - started, 1)
        return result

    # 2. Classify the ticket (SIE gliclass) to pick a strategy.
    result.class_scores = backend.classify(ticket_text, TICKET_LABELS)
    result.ticket_class = result.class_scores[0][0] if result.class_scores else "bug report"

    # 3. Extract structured signals (SIE gliner).
    result.entities = backend.extract(ticket_text, EXTRACT_LABELS)
    extracted_criteria = [
        e["text"] for e in result.entities if e["label"] == "acceptance criterion"
    ]
    for c in extracted_criteria:
        if c not in result.criteria:
            result.criteria.append(c)

    # 4. Retrieve + rerank code chunks (SIE encode + score).
    chunks = chunk_repo(repo)
    query = f"{title}\n{ticket_text}\n" + "\n".join(result.criteria)
    result.localization = localize(backend, chunks, query)
    allowed: list[str] = []
    for row in result.localization:
        if row.in_scope and row.chunk.file not in allowed:
            allowed.append(row.chunk.file)
    # Files the ticket explicitly names join the scope when they exist.
    for e in result.entities:
        if e["label"] == "file path" and (repo / e["text"]).exists():
            if e["text"] not in allowed and not e["text"].startswith("tests/"):
                allowed.append(e["text"])
    result.allowed_files = allowed[:4]

    # 5. Baseline: prove the tests are red before patching.
    sandbox = make_sandbox(repo, out_dir / "sandbox")
    baseline = run_tests(sandbox)
    result.baseline_summary = baseline.summary
    result.notes.append(f"baseline tests: {baseline.summary}")

    file_contents = {
        path: (repo / path).read_text(encoding="utf-8")
        for path in result.allowed_files
    }
    test_contents: dict[str, str] = {}
    for path in result.allowed_files:
        test_path = repo / "tests" / f"test_{Path(path).stem}.py"
        if test_path.exists():
            test_contents[str(test_path.relative_to(repo))] = test_path.read_text(
                encoding="utf-8"
            )

    # 6. Patch -> guardrails -> test gate, with a bounded repair loop.
    feedback = ""
    for attempt in range(1, max_iterations + 1):
        reset_sandbox(sandbox)
        prompt = _patch_prompt(
            ticket_text, result.ticket_class, result.criteria,
            file_contents, baseline.output, feedback,
            test_contents=test_contents,
        )
        try:
            reply = llm.generate(prompt)
        except Exception as exc:  # LLM unavailable: fail this ticket, not the run
            result.iterations.append(
                {"attempt": attempt, "applied": False,
                 "outcome": f"LLM unavailable: {exc!r:.160}"}
            )
            result.notes.append(f"LLM error on attempt {attempt}: {exc!r:.200}")
            break
        diff_text = extract_diff(reply)
        applied, apply_msg = (False, "no diff in reply")
        if diff_text:
            applied, apply_msg = apply_unified_diff(sandbox, diff_text)
        if not applied:
            reply2 = llm.generate(
                _file_contents_prompt(ticket_text, file_contents, apply_msg)
            )
            files = extract_file_contents(reply2)
            files = {
                p: c for p, c in files.items()
                if p in result.allowed_files and c != file_contents.get(p)
            }
            if files:
                apply_file_contents(sandbox, files)
                applied, apply_msg = True, "file-contents fallback applied"
        actual_diff = git_diff(sandbox)
        validation = validate_patch(actual_diff, result.allowed_files, result.ticket_class)
        entry: dict = {"attempt": attempt, "applied": applied, "apply_msg": apply_msg}
        if not applied:
            entry["outcome"] = "patch did not apply"
            feedback = f"Patch failed to apply: {apply_msg}"
            result.iterations.append(entry)
            continue
        if not validation.ok:
            entry["outcome"] = "guardrail violation"
            entry["violations"] = validation.violations
            result.guardrail_log.extend(
                f"attempt {attempt}: {v}" for v in validation.violations
            )
            feedback = "Guardrail violations: " + "; ".join(validation.violations)
            result.iterations.append(entry)
            continue
        tests = run_tests(sandbox)
        entry["tests"] = tests.summary
        result.final_summary = tests.summary
        # Test gate: primary-file tests green + zero new failures + strict
        # improvement. (A repo may carry pre-existing failures from other
        # tickets; the gate must not demand fixing unrelated work, and
        # must never accept a regression. The primary file is the
        # reranker's top pick — the file this ticket is about.)
        baseline_failing = set(baseline.failing)
        new_failures = [t for t in tests.failing if t not in baseline_failing]
        primary_prefix = f"tests/test_{Path(result.allowed_files[0]).stem}.py" \
            if result.allowed_files else ""
        primary_failing = [
            t for t in tests.failing if primary_prefix and t.startswith(primary_prefix)
        ]
        improved = len(tests.failing) < len(baseline_failing)
        entry["new_failures"] = new_failures
        entry["primary_failing"] = primary_failing
        gate_ok = not new_failures and not primary_failing and improved
        if gate_ok:
            entry["outcome"] = "test gate green"
            result.status = "patched"
            result.diff_text = actual_diff
            result.changed_files = validation.changed_files
            result.changed_lines = validation.changed_lines
            if tests.failing:
                result.notes.append(
                    f"{len(tests.failing)} pre-existing failure(s) remain from "
                    f"unrelated tickets: {tests.failing}"
                )
            result.iterations.append(entry)
            break
        entry["outcome"] = "test gate red"
        feedback = (
            f"Test gate failed. New failures: {new_failures or 'none'}. "
            f"Primary-file tests still failing: {primary_failing or 'none'}.\n"
            f"{tests.output[-2500:]}"
        )
        result.iterations.append(entry)

    if ground_truth and result.ticket_id in ground_truth:
        gold = ground_truth[result.ticket_id]
        top_files = []
        for row in result.localization:
            if row.chunk.file not in top_files:
                top_files.append(row.chunk.file)
        hit = [g for g in gold if g in top_files[:5]]
        result.notes.append(
            f"localization vs ground truth: gold={gold} top5_files={top_files[:5]} hit={hit}"
        )

    result.sie_calls = [vars(c) for c in backend.info.calls[sie_call_start:]]
    result.llm_calls = llm.calls[llm_call_start:]
    result.duration_s = round(time.time() - started, 1)
    # The sandbox is evidence, not a deliverable; keep the diff instead.
    shutil.rmtree(sandbox, ignore_errors=True)
    return result


def write_run_artifacts(result: RunResult, out_dir: Path) -> None:
    from .report import render_report

    out_dir.mkdir(parents=True, exist_ok=True)
    if result.diff_text:
        (out_dir / "patch.diff").write_text(result.diff_text)
    (out_dir / "report.md").write_text(render_report(result))
    payload = {
        "ticket_id": result.ticket_id,
        "title": result.title,
        "status": result.status,
        "backend": result.backend_name,
        "ticket_class": result.ticket_class,
        "class_scores": result.class_scores,
        "criteria": result.criteria,
        "allowed_files": result.allowed_files,
        "baseline_summary": result.baseline_summary,
        "final_summary": result.final_summary,
        "changed_files": result.changed_files,
        "changed_lines": result.changed_lines,
        "iterations": result.iterations,
        "guardrail_log": result.guardrail_log,
        "sie_calls": result.sie_calls,
        "llm_calls": result.llm_calls,
        "duration_s": result.duration_s,
        "notes": result.notes,
        "localization": [
            {
                "chunk": row.chunk.id,
                "encode_rank": row.encode_rank,
                "encode_score": round(row.encode_score, 4),
                "rerank_rank": row.rerank_rank,
                "rerank_score": row.rerank_score,
                "in_scope": row.in_scope,
            }
            for row in result.localization
        ],
    }
    (out_dir / "run.json").write_text(json.dumps(payload, indent=1))
