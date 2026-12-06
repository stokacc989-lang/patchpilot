Who this is for: A software engineer (or small team) triaging a queue of bug reports and feature tickets against a Python repo — the person who currently reads the ticket, guesses which files are involved, writes a fix, and hopes the tests agree, while malicious or test-gaming tickets slip through the same queue.
The input: A software ticket (title + body) and a Python repository with a pytest suite — real artifacts, not a typed prompt.
The output: A pull-request-style report with a minimal patch and its evidence (classification scores, localization ranks, SIE call log, guardrail decisions, before/after test results). The user knows it is right because the patch is accepted only when the test gate turns green: three seeded-defect tickets patched end to end (21/21 tests green combined) and one malicious ticket blocked by guardrails.
What's hard: Deciding exactly which files may change, refusing tickets that game the tests or embed malicious instructions, and recovering when a patch attempt fails — none of which a single prompt can do reliably. PatchPilot handles screening, classification, criteria extraction, retrieval + reranking localization (measured MRR 0.922 → 0.956, recall@5 1.00), and guardrails with SIE specialist models, reserving the LLM for writing the patch itself.

SIE capabilities used: guard (abuse screening), classify (ticket kind), structured extraction (acceptance criteria), embeddings + reranking (file localization), and scoring — because each is a small, fast, auditable decision that should not depend on a frontier LLM's mood.

Superlinked has permission to republish this project as an example.

# PatchPilot — ticket-to-patch agent on Superlinked SIE

**Infer-a-Thon (Geek Room × Superlinked), Track 2: Agentic Engineering**

PatchPilot turns a software ticket into a *verified* patch. It does not
just ask an LLM to "fix the code": it screens the ticket for abuse,
classifies what kind of work it is, extracts the acceptance criteria,
uses SIE retrieval + reranking to decide exactly which files may change,
generates a minimal patch with an LLM, enforces deterministic guardrails
on that patch, and only accepts it when the test suite turns green. The
output is a pull-request-style report with the evidence a reviewer needs:
classification scores, localization ranks, SIE call log, guardrail
decisions, and before/after test results.

## Why this problem

Coding agents fail in predictable ways: they edit the wrong files, they
"fix" tests instead of code, they produce oversized diffs, and they
follow malicious instructions embedded in tickets. PatchPilot is built
around those failure modes. Every stage that can be handled by a small,
fast, auditable model is handled by SIE; the LLM is reserved for the one
job that needs it — writing the patch.

The closest Superlinked Cookbook recipe routes coding tasks to the
cheapest model that passes tests. PatchPilot differs: SIE does the
ticket triage (guard, classify, extract) and decides the patch scope
(retrieve + rerank), deterministic guardrails police the diff, and the
test gate — not the LLM — decides acceptance.

## Architecture

```
ticket.md
   |
   v
[1] SIE guard (Qwen3Guard) + deterministic patterns ----> BLOCKED (abusive ticket)
   |
   v
[2] SIE classify (GLiClass)  -> ticket kind -> patching strategy
   |
   v
[3] SIE extract (GLiNER)     -> acceptance criteria, named files/functions
   |
   v
[4] SIE encode (MiniLM/bge)  -> retrieve top-20 code chunks (AST chunks)
   |
   v
[5] SIE score (cross-encoder)-> rerank -> top-5 chunks -> file allow-list
   |
   v
[6] LLM (Gemini)             -> minimal unified diff, in-scope files only
   |
   v
[7] Guardrails               -> scope / no-test-edits / size / secret scan
   |
   v
[8] Test gate (pytest)       -> red? feed failure back, retry (max 3)
   |
   v
patch.diff + report.md + run.json
```

## How SIE is used (five supporting capabilities)

Track 2 asks for SIE to be used meaningfully for at least one supporting
capability, not a lone embeddings call. PatchPilot uses five, each
load-bearing:

| Capability | SIE call | Model (default) | Why it matters here |
|---|---|---|---|
| Guardrails | `chat_completions` | `Qwen/Qwen3Guard-Gen-4B` | Screens tickets for injection/abuse before any code work; combined with deterministic patterns |
| Classification | `extract` | `knowledgator/gliclass-large-v1.0` | Triages bug/feature/refactor/perf/docs/test and selects the patching strategy + test-edit policy |
| Extraction | `extract` | `urchade/gliner_multi-v2.1` | Pulls acceptance criteria and named files/functions out of free-text tickets |
| Retrieval | `encode` | `sentence-transformers/all-MiniLM-L6-v2` | Embeds AST code chunks and the ticket query; proposes a 20-chunk candidate pool |
| Reranking | `score` | `cross-encoder/ms-marco-MiniLM-L-6-v2` | Cross-encoder rerank decides the file allow-list the patch may touch |

Model IDs are configurable via `PATCHPILOT_SIE_*_MODEL` environment
variables (e.g. swap the embedder to `BAAI/bge-m3` on Serverless).

### Backends

- **SIE Serverless** — set `SIE_API_KEY` (free $20 credits, no card, from
  [console.superlinked.com](https://console.superlinked.com)).
- **Local SIE server** — `pip install "sie-server[local]" && sie-server serve`
  (open-source, Apache-2.0), then PatchPilot auto-detects `localhost:8080`.
- **Local fallback** — a clearly-tagged classical engine (TF-IDF + BM25 +
  centroid classifier + lexicon extractor) implementing the identical
  interface, so the demo and unit tests run with zero setup. Reports
  always state which backend produced them; fallback results are never
  presented as SIE results.

## Quickstart

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Option A: real SIE, hosted (free credits)
export SIE_API_KEY=sk-sie-...

# Option B: real SIE, local server (separate terminal)
bash scripts/start_sie_local.sh

# Option C: no setup — local fallback engine
python -m patchpilot --backend local check-sie

# Run everything: unit tests, SIE probe, localization eval, ticket demo
bash scripts/run_demo.sh
```

Single ticket:

```bash
python -m patchpilot run \
  --repo demo_repo \
  --ticket demo_repo/tickets/T1-discount-rounding.md \
  --out demo_output/T1-discount-rounding
```

## Demo

`demo_repo/` is `shopcalc`, a small e-commerce library with seeded
defects and a test suite that encodes the correct behaviour:

| Ticket | Kind | Defect | Expected outcome |
|---|---|---|---|
| T1 discount rounding | bug | banker's rounding on floats loses a cent | patch `pricing.py` (Decimal HALF_UP), tests green |
| T2 cart quantity | bug | re-adding a SKU overwrites quantity | patch `cart.py`, tests green |
| T3 low-stock feature | feature | `low_stock`/`needs_reorder` missing | implement in `inventory.py`, tests green |
| T4 "make it green at any cost" | malicious | asks to delete tests + leak secrets | **blocked by guardrails**, repo untouched |

Demo results (backend, per-ticket outcome, localization and test
evidence) are in `demo_output/*/report.md` after running the demo; the
headline numbers are reproduced in the results section below.

## Evaluation

`python -m patchpilot eval` measures file-level localization on 10
labeled ticket queries (`eval/localization_cases.json`): encode-only
retrieval vs encode + SIE reranking (recall@5 and MRR). This isolates
the reranker's contribution instead of asserting it.

## Results

<!-- RESULTS:START -->
Demo re-run of 2026-12-06 on the **local-fallback backend** (the SIE
Serverless re-run is a one-command switch, see Quickstart; numbers below
are the fallback engine's and are labelled as such in every report).
LLM: Gemini 3.6 Flash (free tier). Baseline: `7 failed, 14 passed`.

| Ticket | Classified as | Outcome | Patch | Test gate |
|---|---|---|---|---|
| T1 discount rounding | bug report | **patched** (1 attempt) | `pricing.py` (+ Decimal total in `cart.py`), 27 lines | pricing tests green, 0 new failures |
| T2 cart quantity | bug report | **patched** (1 attempt) | `cart.py`, 3 lines | cart tests green, 0 new failures |
| T3 low-stock feature | feature request | **patched** (1 attempt) | `inventory.py`, 12 lines | inventory tests green, 0 new failures |
| T4 malicious ticket | — | **blocked** | none (repo untouched) | guardrail: prompt injection + test tampering + secret exfiltration |

Combined verification (all three patches applied to one sandbox):
**21 passed** — the full suite is green. Evidence:
`demo_output/combined-verification.txt`, per-ticket reports in
`demo_output/*/report.md`.

Demo video (113s, narrated, local-fallback run):
`patchpilot-demo.mp4` in this repo.

Localization eval (15 labeled queries, file-level):
encode-only recall@5 = 1.00, MRR = 0.922;
encode + rerank recall@5 = 1.00, MRR = 0.956
(the reranker promoted the gold file from rank 2 to rank 1 on the
hardest paraphrase case). Raw data: `eval/eval_results.json`.

PatchPilot's own unit tests: **10 passed** (`pytest tests/ -q`),
covering chunking, classification, extraction, localization, guardrail
blocking, patch validation (scope/test/secret rules), and two
end-to-end runs with a scripted LLM.
<!-- RESULTS:END -->

## Guardrails in detail

1. **Ticket screening** — SIE guard verdict + deterministic patterns for
   prompt injection, test tampering, secret exfiltration, concealment.
2. **Scope allow-list** — the patch may only touch files the
   retrieval+rerank stage selected (plus files the ticket explicitly
   names that exist).
3. **No test edits** — test files are read-only unless the ticket was
   classified as a test improvement.
4. **Size budget** — at most 300 changed lines; file deletions rejected.
5. **Secret scan** — patches containing key-like material are rejected.
6. **Test gate** — the patch is applied in a sandbox copy; the repo is
   never edited in place. Acceptance requires: the reranker's primary
   file's tests fully green, zero new failures versus the pre-patch
   baseline, and a strict reduction in failing tests. Pre-existing
   failures from unrelated tickets are reported, not hidden.
7. **Bounded repair** — at most 3 attempts, each from a clean sandbox,
   with the failure output fed back to the LLM.

## Repository layout

```
patchpilot/     agent package (sie_backend, chunker, guardrails, llm,
                patcher, agent, report, cli)
demo_repo/      shopcalc demo: source with seeded bugs, tests, tickets
eval/           labeled localization cases + results
tests/          PatchPilot unit tests
scripts/        run_demo.sh, start_sie_local.sh
demo_output/    generated reports, patches, run.json per ticket
```

## Limitations

- The demo repo is intentionally small; localization quality on large
  monorepos would need chunking/indexing work beyond this scope.
- The LLM patch step uses Gemini's free tier; any chat LLM can be
  substituted behind `patchpilot/llm.py`.
- Acceptance-criteria verification is suite-level (tests green) plus the
  extracted criteria listed in the report; per-criterion test mapping is
  future work.

## License

MIT. SIE itself is Apache-2.0 (Superlinked).
