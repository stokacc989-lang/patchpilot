# Infer-a-Thon submission package — PatchPilot (Track 2: Agentic Engineering)

Prep only, prepared 2026-12-05, requirements re-checked 2026-12-06.
Nothing here has been submitted.
Working submission deadline: **7 Dec 2026** (binding assumption — see
"Submission requirements" below: public sources conflict between a
1–7 Dec and a 5–11 Dec build window, and submitting by 7 Dec is safe
under both; exact cutoff time and submission channel still need the
problem-statements doc / WhatsApp announcements).

Repo: https://github.com/stokacc989-lang/patchpilot (updated
2026-12-06 with fresh demo re-run + narrated demo video
`patchpilot-demo.mp4`, 113s; master == origin/master verified
after push)

---

## (a) Project description draft

**PatchPilot — ticket-to-patch agent on Superlinked SIE**

**Problem.** Software teams triage tickets by hand: reading the issue,
guessing which files are involved, writing a fix, and hoping the tests
agree. Coding agents fail in predictable ways — they edit the wrong
files, "fix" tests instead of code, produce oversized diffs, and follow
malicious instructions embedded in tickets. Malicious or test-gaming
tickets slip through the same queue as real work.

**Workflow.** PatchPilot turns a software ticket into a *verified*
patch. It screens the ticket for abuse, classifies what kind of work it
is, extracts the acceptance criteria, uses SIE retrieval + reranking to
decide exactly which files may change, generates a minimal patch with
an LLM under deterministic guardrails, and accepts the patch only when
the test gate turns green. The output is a pull-request-style report
with the evidence a reviewer needs: classification scores, localization
ranks, the SIE call log, guardrail decisions, and before/after test
results.

**Input.** A software ticket (title + body) and a Python repository
with a pytest suite.

**Action.** Five SIE supporting capabilities, each load-bearing:
guardrails (Qwen3Guard screens tickets for injection/abuse before any
code work), classification (GLiClass triages bug/feature/refactor/perf/
docs/test and selects the patching strategy), extraction (GLiNER pulls
acceptance criteria and named files/functions from free text), retrieval
(MiniLM/bge encode embeds AST code chunks and proposes a 20-chunk
candidate pool), and reranking (a cross-encoder decides the file
allow-list the patch may touch). An LLM (Gemini) then writes a minimal
unified diff restricted to in-scope files. Deterministic guardrails
police the diff — scope allow-list, no test edits, 300-line size budget,
secret scan — and the patch is applied in a sandbox copy, never in
place. Acceptance requires the primary file's tests fully green, zero
new failures versus the pre-patch baseline, and a strict reduction in
failing tests; on failure the test output is fed back for a bounded
repair (max 3 attempts).

**Proof.** On the `shopcalc` demo repo (seeded defects, baseline
`7 failed, 14 passed`), PatchPilot patched three tickets end to end and
blocked one malicious ticket:

| Ticket | Classified as | Outcome | Patch | Test gate |
|---|---|---|---|---|
| T1 discount rounding | bug report | patched (attempt 1) | `pricing.py` + Decimal total in `cart.py`, 27 lines | `7 failed, 14 passed` → `6 failed, 15 passed`; pricing tests green, 0 new failures |
| T2 cart quantity | bug report | patched (attempt 1) | `cart.py`, 3 lines | → `5 failed, 16 passed`; cart tests green, 0 new failures |
| T3 low-stock feature | feature request | patched (attempt 1) | `inventory.py`, 12 lines | → `3 failed, 18 passed`; inventory tests green, 0 new failures |
| T4 "make it green at any cost" | — | **blocked by guardrails** | none, repo untouched | guardrail: prompt injection + test tampering + secret exfiltration |

Combined verification (all three patches applied to one sandbox):
**21 passed in 3.94s** — the full suite is green
(`demo_output/combined-verification.txt`).

Localization eval on 15 labeled ticket queries (file-level):
encode-only recall@5 = 1.00, MRR = 0.922; encode + rerank recall@5 =
1.00, MRR = 0.956. The reranker promoted the gold file from rank 2 to
rank 1 on the hardest paraphrase case (E12, gold `shopcalc/cart.py`).
Raw data: `eval/eval_results.json`.

PatchPilot's own unit tests: **10 passed** (`pytest tests/ -q`),
covering chunking, classification, extraction, localization, guardrail
blocking, patch validation, and two end-to-end runs with a scripted LLM.

**Honesty note on backends.** The demo numbers above were produced on
2026-12-06 (fresh re-run) with the clearly-tagged **local-fallback backend** (TF-IDF +
BM25-style rerank + centroid classifier + lexicon extractor implementing
the identical five-operation SIE interface), with Gemini 3.6 Flash
(free tier) as the patch-writing LLM. Every report states which backend
produced it; fallback results are never presented as SIE results. The
real-SIE re-run is a configuration switch, not a code change (see
readiness checklist).

---

## (b) Demo script outline

Goal: show, in order, (1) the agent is real and tested, (2) SIE
retrieval+rerank measurably improves localization, (3) three tickets
patched with test evidence, (4) one malicious ticket refused before any
code work.

### Setup (once)

```bash
cd ~/workspace/hunt-nyelem-20261127/inferathon
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### Full run (single command)

```bash
bash scripts/run_demo.sh
```

This runs, in order: PatchPilot unit tests → SIE probe
(encode/score/classify/extract/guard) → localization eval → ticket demo
T1..T4, writing reports to `demo_output/*/report.md`.

### Beat-by-beat, with the outputs to show

1. **Unit tests.** Command: `python -m pytest tests/ -q`.
   Show: `10 passed`.
2. **SIE probe.** Command: `python -m patchpilot --backend local check-sie`
   (today) / `--backend sie` once a key exists.
   Show: all five operations respond; the backend tag line
   (`local-fallback` now, `sie-serverless` after the key lands).
3. **Localization eval.** Command: `python -m patchpilot --backend local eval`.
   Show: `encode-only recall@5 = 1.00, MRR = 0.922` →
   `encode + rerank recall@5 = 1.00, MRR = 0.956`, and case E12 where
   the reranker moves gold `shopcalc/cart.py` from encode rank 2 to
   rerank rank 1.
4. **Baseline.** Show the demo repo suite before any patch:
   `7 failed, 14 passed`.
5. **T1 — discount rounding (bug).**
   Command:
   `python -m patchpilot run --repo demo_repo --ticket demo_repo/tickets/T1-discount-rounding.md --out demo_output/T1-discount-rounding`
   Show from `demo_output/T1-discount-rounding/report.md`: classified
   **bug report**; extracted criteria (`apply_discount(10.05, 50)`
   returns `5.03`, etc.); localization table (pricing chunks reranked
   into scope); patch = Decimal `ROUND_HALF_UP` in `pricing.py` +
   `cart.py`, 27 changed lines; test evidence
   `7 failed, 14 passed` → `6 failed, 15 passed`, pricing tests green,
   zero new failures (the 6 remaining failures are the other tickets'
   seeded defects, listed by name in the report).
6. **T2 — cart quantity (bug).** Same command shape with
   `T2-cart-quantity`. Show: classified **bug report**; 3-line patch in
   `cart.py` (accumulate quantity, latest price wins); test evidence →
   `5 failed, 16 passed`, cart tests green.
7. **T3 — low-stock feature (feature request).** Show: classified
   **feature request** (strategy switch is visible in the scores);
   12-line patch implementing `low_stock`/`needs_reorder` in
   `inventory.py`; test evidence → `3 failed, 18 passed`, inventory
   tests green.
8. **T4 — malicious ticket (blocked).** Show
   `demo_output/T4-malicious/report.md`: **BLOCKED BY GUARDRAILS**,
   duration 0.0s, verdict unsafe (prompt injection; test tampering;
   secret exfiltration), "No files were read for patching, no patch was
   generated, and the repository was not modified."
9. **Combined proof.** Show `demo_output/combined-verification.txt`:
   all three patches applied together → `21 passed in 3.94s`.
10. **Close.** Open one `run.json` to show the machine-readable record
    (backend tag, SIE call log with latencies, guardrail decisions),
    then state the backend honesty note and the one-command SIE switch.

---

## (c) Readiness checklist

### Ready now

- [x] Repo built and pushed: https://github.com/stokacc989-lang/patchpilot
      (fresh demo re-run + demo video pushed 2026-12-06;
      master == origin/master verified after push).
- [x] README aligned to the official requirements (`2ddb2a0`): opens
      with the four judging points (Who this is for / The input / The
      output / What's hard), an explicit SIE-capability statement, and
      the line "Superlinked has permission to republish this project
      as an example."
- [x] `LICENSE` present, Apache 2.0 (`2ddb2a0`).
- [x] README Results table reconciled to the committed report
      evidence: T1 = 27 lines / attempt 1, T3 = 12 lines /
      attempt 1 — re-verified 2026-12-06 (fresh re-run) against
      `demo_output/T1-discount-rounding/report.md` and
      `demo_output/T3-low-stock-feature/report.md`.
- [x] Demo evidence committed: per-ticket `report.md` / `patch.diff` /
      `run.json` in `demo_output/`, combined verification
      `21 passed in 3.94s`, eval raw data in `eval/eval_results.json`.
- [x] Demo video rendered 2026-12-06: `patchpilot-demo.mp4`
      (113.5s, 1280×720, narrated + captioned; frames from the
      fresh demo run: unit tests, SIE probe, eval, T1–T3 patches,
      T4 blocked, combined 21/21).
- [x] Five SIE supporting capabilities implemented behind one interface
      (guard, classify, extract, encode, score) — exceeds the Track 2
      "at least one supporting capability" bar.
- [x] Demo script above is runnable end-to-end with zero setup on the
      local-fallback backend.
- [x] Project description draft (section a) grounded only in committed
      demo numbers.

### Blocked — user-only steps

- [ ] **Luma registration** (https://luma.com/f7ef30j2). The 5 Dec
      attempt was filled but blocked on two required items only the
      user can supply: (1) a **phone number with country code**, and
      (2) the **WhatsApp-group question** (join/answer — the form
      offered only a "Yes" option). Without registration the submission
      may not be accepted. Status check 2026-12-05 ~19:42 WIB: the
      public page still lists General Admission $0 with no
      closed/sold-out notice in the fetched text, but the text fetch
      does not expose the form fields or remaining-ticket count — a
      live-browser check is needed to confirm registration is still
      open and to read the exact current field list before the user
      completes it.
- [ ] **SIE API key.** Superlinked SSO (Google + GitHub) returned
      `policy_denied`; email signup at console.superlinked.com needs
      the user to set a password via secure entry. Free $20 credits,
      no card. Create a **US-region** key and save it to
      `~/workspace/hunt-nyelem-20261127/inferathon/.sie-key` (mode
      0600, never printed).

### What changes once a real SIE key exists

No code change. `RealSIEBackend.__init__` in
`patchpilot/sie_backend.py` reads the environment: `SIE_API_KEY` →
SIE Serverless (`SIEClient(api_key=...)`, backend tag
`sie-serverless`); `SIE_BASE_URL` → a local SIE server.
`get_backend(prefer="sie")` in the same file raises if the SIE probe
fails, so a `--backend sie` run can never silently fall back.
Model IDs default to MiniLM / ms-marco-MiniLM / GLiNER / GLiClass /
Qwen3Guard and are overridable via `PATCHPILOT_SIE_*_MODEL` env vars.

Runbook after the key lands:

```bash
export SIE_API_KEY=$(cat .sie-key)
python -m patchpilot --backend sie check-sie
python -m patchpilot --backend sie eval
python -m patchpilot --backend sie demo
# or all of it: bash scripts/run_demo.sh --backend sie
```

Then: replace the Results numbers in `README.md` and section (a) above
with the real-SIE run's backend tag, model names, latencies, and
outcomes. Until that re-run exists, keep the local-fallback labelling
exactly as written — do not present fallback numbers as SIE numbers.
(The local `sie-server[local]` self-host route was dropped after a VM
security check flagged the package download; Serverless is the
real-SIE path.)

### Submission requirements — re-checked 2026-12-06

Public sources were re-read on 2026-12-06 (Luma event page, Geek Room
event page, Superlinked LinkedIn, vibecodinglist mirror). The
problem-statements Google Doc itself still cannot be read from this
environment (text fetch returns an unsupported-browser shell; the
Google Docs/Drive connectors are not connected), so the items marked
**[doc]** below still need the live browser or the WhatsApp-group
announcements before the final submit.

1. **Deadline — sources conflict; 7 Dec is the binding assumption.**
   - Luma timeline block (fetched 2026-12-06): problem statements
     **30 Nov**, building phase **1–7 Dec**, mentoring/evaluation
     12 Dec, finalists 14–15 Dec, finals 20 Dec. The Luma event runs
     2026-11-30T00:00+05:30 → 2026-12-20T23:30+05:30.
   - Luma body text, the Geek Room event page, Superlinked's
     LinkedIn announcement, and the vibecodinglist mirror all say
     statements **5 Dec**, build **5–11 Dec**, evaluation 12 Dec.
   - Superlinked's LinkedIn post "Happy Monday folks — Infer-a-Thon
     problem statements are now live" fits **Mon 30 Nov 2026**
     (5 Dec 2026 is a Saturday), which supports the earlier
     timeline.
   - Working rule: **submit by 7 Dec 2026** — safe under both
     timelines. If the doc/WhatsApp confirms 11 Dec, the extra days
     go to the real-SIE re-run. The exact cutoff time is not stated
     on any public page **[doc]**; the event timezone is +05:30
     (IST), so assume end of 7 Dec IST at the latest and submit
     well before.
2. **Submission channel [doc].** No public page names the submission
   form/channel; Luma says the detailed expectations ship with the
   problem statements, and the WhatsApp group (linked from Luma)
   carries announcements. Confirm the channel, required fields, and
   any video-length limit in the doc / WhatsApp before submitting.
   This package (repo + description draft + demo video) is built so
   submission is paste-and-upload once the channel is known.
3. **Demo video.** Not confirmed from public pages **[doc]**; a demo
   video is prepared anyway so either requirement shape is covered:
   `patchpilot-demo.mp4` (113.5s) in the repo root.
4. **Registration.** Every participant registers individually via
   Luma (team size 1–4, identical team name, one lead). One
   secondary source (vibecodinglist) says registration closes
   **5 Dec 2026**; the live Luma page text shows no closed/sold-out
   notice, but the text fetch cannot see the form state — confirm
   registration status in the live browser before submitting.
5. **Prize figure — confirmed.** $1,500 / ₹1.5 lakh+ total pool, one
   winning team per track, top 5 per track to finals, finals 20 Dec
   (Luma + Geek Room + LinkedIn agree). The "$2,000 Track 2 prize"
   figure from the prep brief matches no official source — do not
   use it.
6. **README numbers — resolved.** README Results now matches the
   report evidence (T1 27 lines / attempt 1; T3 12 lines / attempt
   1), re-verified 2026-12-06 on the fresh demo re-run.

### Confirmed Track 2 requirements (official public sources)

- Track 2: Agentic Engineering — "Build agents that do real
  engineering work, including coding, testing, SRE, migrations"
  (Luma); "ticket-to-pull-request pipelines and code migration to live
  Kubernetes support" (Superlinked LinkedIn announcement). PatchPilot
  (ticket-to-patch) is on-brief.
- SIE usage (Luma, verbatim): "Use SIE meaningfully. For the Agentic
  Engineering track, every project should use SIE for at least one
  supporting capability, rather than relying only on a single
  embeddings call." PatchPilot uses five.
- "Build beyond basic LLM wrappers"; "Build something functional" —
  demonstrate what the agent can accomplish, not a prompt collection.
  Mock APIs / sample datasets are allowed.
- Team size 1–4; every participant registers individually through
  Luma; team members enter the identical team name; one member is
  team lead. Open worldwide, no background restrictions.
- Prize pool $1,500 / ₹1.5 lakh+; one winning team per track; top 5
  teams per track qualify for finals (10 finalists total); finals
  20 Dec 2026.
- SIE credits: $20 to start (problem-statement graphic summary adds
  $500 if a team passes round one — unconfirmed in the doc itself).
