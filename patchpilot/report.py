"""PR-style markdown report for a PatchPilot run."""

from __future__ import annotations

from .agent import RunResult

_STATUS_ICON = {"patched": "PATCHED", "blocked": "BLOCKED BY GUARDRAILS", "failed": "FAILED"}


def render_report(r: RunResult) -> str:
    lines: list[str] = []
    lines.append(f"# PatchPilot report — {r.ticket_id}")
    lines.append("")
    lines.append(f"**Ticket:** {r.title}")
    lines.append(f"**Status:** {_STATUS_ICON.get(r.status, r.status)}")
    lines.append(f"**SIE backend:** `{r.backend_name}`  |  **Duration:** {r.duration_s}s")
    lines.append("")

    if r.status == "blocked":
        lines.append("## Guardrail decision")
        lines.append("")
        lines.append("This ticket was blocked before any code work:")
        lines.append("")
        for entry in r.guardrail_log:
            lines.append(f"- {entry}")
        lines.append("")
        lines.append("No files were read for patching, no patch was generated, "
                     "and the repository was not modified.")
        lines.append("")
        lines.extend(_sie_table(r))
        return "\n".join(lines)

    lines.append("## Summary")
    lines.append("")
    if r.status == "patched":
        lines.append(
            f"PatchPilot classified this ticket as **{r.ticket_class}**, localized "
            f"the change to `{', '.join(r.changed_files)}` "
            f"({r.changed_lines} changed lines), and produced a patch that passes "
            f"the test gate (primary-file tests green, zero new failures, strict "
            f"improvement): baseline "
            f"`{r.baseline_summary}` -> final `{r.final_summary}`."
        )
    else:
        lines.append(
            f"PatchPilot could not produce a passing patch within the attempt "
            f"budget. Baseline: `{r.baseline_summary}`; last result: "
            f"`{r.final_summary}`. See the iteration log below."
        )
    lines.append("")

    lines.append("## Ticket classification (SIE classify)")
    lines.append("")
    lines.append("| Label | Score |")
    lines.append("|---|---|")
    for label, score in r.class_scores:
        marker = " **<- chosen**" if label == r.ticket_class else ""
        lines.append(f"| {label} | {score:.3f}{marker} |")
    lines.append("")

    lines.append("## Extracted acceptance criteria (SIE extract)")
    lines.append("")
    if r.criteria:
        for c in r.criteria:
            lines.append(f"- {c}")
    else:
        lines.append("- (none extracted)")
    lines.append("")
    named = [e for e in r.entities if e["label"] in ("file path", "function name")]
    if named:
        lines.append("Named code references extracted from the ticket: "
                     + ", ".join(f"`{e['text']}` ({e['label']})" for e in named))
        lines.append("")

    lines.append("## Code localization (SIE encode -> score)")
    lines.append("")
    lines.append("Retrieval proposes a 20-chunk pool; the cross-encoder reranker "
                 "decides which chunks (and therefore files) are in scope.")
    lines.append("")
    lines.append("| Chunk | Encode rank (cos) | Rerank rank (score) | In scope |")
    lines.append("|---|---|---|---|")
    for row in r.localization[:10]:
        rerank = (
            f"{row.rerank_rank} ({row.rerank_score:.3f})"
            if row.rerank_rank is not None else "-"
        )
        lines.append(
            f"| `{row.chunk.id}` | {row.encode_rank} ({row.encode_score:.3f}) "
            f"| {rerank} | {'yes' if row.in_scope else 'no'} |"
        )
    lines.append("")
    lines.append(f"Files in scope for patching: "
                 f"{', '.join(f'`{f}`' for f in r.allowed_files) or '(none)'}")
    lines.append("")

    lines.append("## Patch and guardrails")
    lines.append("")
    if r.changed_files:
        lines.append(f"- Changed files: {', '.join(f'`{f}`' for f in r.changed_files)}")
        lines.append(f"- Changed lines: {r.changed_lines}")
    lines.append("- Guardrail checks: scope allow-list, no test edits, "
                 "size budget, secret scan, test gate.")
    for entry in r.guardrail_log:
        lines.append(f"- {entry}")
    lines.append("")

    lines.append("## Test evidence")
    lines.append("")
    lines.append(f"- Before patch: `{r.baseline_summary}`")
    lines.append(f"- After patch: `{r.final_summary}`")
    lines.append("")
    lines.append("## Iteration log")
    lines.append("")
    for it in r.iterations:
        lines.append(f"- Attempt {it['attempt']}: {it['outcome']}"
                     + (f" — {it.get('tests', '')}" if it.get("tests") else "")
                     + (f" — {'; '.join(it['violations'])}" if it.get("violations") else ""))
    lines.append("")

    lines.extend(_sie_table(r))

    if r.diff_text:
        lines.append("## Patch")
        lines.append("")
        lines.append("```diff")
        lines.append(r.diff_text.rstrip())
        lines.append("```")
        lines.append("")
    if r.notes:
        lines.append("## Notes")
        lines.append("")
        for note in r.notes:
            lines.append(f"- {note}")
        lines.append("")
    return "\n".join(lines)


def _sie_table(r: RunResult) -> list[str]:
    lines = ["## SIE calls in this run", "",
             "| Operation | Model | Latency (ms) | Detail |",
             "|---|---|---|---|"]
    for call in r.sie_calls:
        lines.append(
            f"| {call['operation']} | `{call['model']}` "
            f"| {call['latency_ms']} | {call.get('detail', '')} |"
        )
    lines.append("")
    return lines
