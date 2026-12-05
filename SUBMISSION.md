# Infer-a-Thon submission checklist (Track 2: Agentic Engineering)

Status as of 2026-12-05. Items marked **[browser]** need the main agent's
live browser (this builder ran headless).

## Confirmed from official sources

- Event: Infer-a-Thon, Geek Room × Superlinked. Prize pool $1,500 /
  ₹1.5 lakh+, one winning team per track, top-5 per track to finals.
- Timeline (LinkedIn announcement + Luma): build **5–11 Dec 2026**,
  mentoring/evaluation 12 Dec, finalists 14–15 Dec, finals 20 Dec.
  ⚠️ The Luma page also contains an older timeline block (statements
  30 Nov, build 1–7 Dec). Treat 11 Dec as the working deadline but
  confirm the exact submission cutoff + timezone from the problem
  statement doc / WhatsApp group.
- Track 2 brief (LinkedIn): "Build agents for real engineering work,
  from ticket-to-pull-request pipelines and code migration to live
  Kubernetes support." PatchPilot (ticket-to-patch) is on-brief.
- SIE requirement (Luma): use SIE meaningfully for ≥1 supporting
  capability (retrieval, reranking, classification, extraction,
  guardrails) — PatchPilot uses all five.
- Registration: Luma https://luma.com/f7ef30j2 (parent is registering).

## Still to confirm **[browser]**

1. Problem statements doc (submission format, exact deadline, judging
   criteria, video/form/GitHub requirements):
   https://docs.google.com/document/d/1WWQrRUKV_aTIXQmEFK6JAyJlaMu_EO0FhKWhgwlS-L8/edit?tab=t.0
   (text-fetch could not read it; needs a real browser session).
2. WhatsApp group announcements (linked from the Luma page) for the
   submission link and any schedule changes.

## SIE Serverless API key (free, no card) **[browser]**

1. Open https://console.superlinked.com and sign in with Google
   (junikovlak@gmail.com). New accounts get **$20 free credits, no card**.
2. Create an API key in the **US region** (EU keys cannot run inference
   yet, per the SIE FAQ).
3. Save the key to `~/workspace/hunt-nyelem-20261127/inferathon/.sie-key`
   with mode 0600 (never print it in chat/logs).
4. Then re-run the demo on real SIE:
   `SIE_API_KEY=$(cat .sie-key) python -m patchpilot --backend sie demo`
   and `... --backend sie eval`. No code changes needed; reports will
   show backend `sie-serverless` with real model names + latencies.
5. Optional: apply for the $500 launch credits in the console.

Note: the local SIE server route (`pip install "sie-server[local]"`) was
dropped after a security check flagged the package download in this VM;
Serverless is the real-SIE path. The demo also runs fully offline on the
tagged local-fallback backend.

## Deliverables in this folder

- `patchpilot/` — agent package; `tests/` — 10 unit tests (passing).
- `demo_repo/` — shopcalc demo (3 seeded defects + 1 malicious ticket).
- `demo_output/` — per-ticket `report.md`, `patch.diff`, `run.json`,
  plus `combined-verification.txt` (all patches applied, full suite).
- `eval/` — localization eval (encode vs encode+rerank).
- `README.md` — problem, architecture, SIE usage, results.
- `build.log` — build/demo evidence trail.

## Remaining work before submit

- [ ] Read problem statements doc; align submission format (video length,
      form fields, repo visibility) **[browser]**
- [ ] Get SIE Serverless key; re-run demo + eval on real SIE; paste real
      numbers into README results **[browser for key]**
- [ ] Record demo video (screen capture of `bash scripts/run_demo.sh`
      + report walkthrough) — likely required; confirm in doc
- [ ] Publish repo (GitHub) if required; add `.gitignore` for caches
- [ ] Submit before the confirmed cutoff; keep screenshots/receipts
