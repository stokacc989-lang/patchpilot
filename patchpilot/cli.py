"""PatchPilot command line interface.

Examples:
    python -m patchpilot run --repo demo_repo --ticket demo_repo/tickets/T1-discount-rounding.md --out demo_output/T1
    python -m patchpilot demo
    python -m patchpilot eval
    python -m patchpilot check-sie
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .agent import localize, run_ticket, write_run_artifacts
from .chunker import chunk_repo
from .llm import GeminiLLM
from .sie_backend import get_backend

ROOT = Path(__file__).resolve().parent.parent


def _load_ground_truth(repo: Path) -> dict:
    path = repo / "ground_truth.json"
    return json.loads(path.read_text()) if path.exists() else {}


def cmd_run(args: argparse.Namespace) -> int:
    repo = Path(args.repo)
    backend = get_backend(args.backend)
    llm = GeminiLLM(cache_dir=ROOT / ".llm-cache", offline=args.offline)
    result = run_ticket(
        repo, Path(args.ticket), Path(args.out), backend, llm,
        ground_truth=_load_ground_truth(repo),
    )
    write_run_artifacts(result, Path(args.out))
    print(f"[{result.ticket_id}] status={result.status} class={result.ticket_class} "
          f"backend={result.backend_name} tests: {result.baseline_summary} -> "
          f"{result.final_summary}")
    print(f"report: {Path(args.out) / 'report.md'}")
    return 0 if result.status in ("patched", "blocked") else 1


def cmd_demo(args: argparse.Namespace) -> int:
    repo = ROOT / "demo_repo"
    out_root = ROOT / "demo_output"
    backend = get_backend(args.backend)
    print(f"SIE backend: {backend.info.name} ({backend.info.detail})")
    llm = GeminiLLM(cache_dir=ROOT / ".llm-cache", offline=args.offline)
    ground_truth = _load_ground_truth(repo)
    rows = []
    for ticket in sorted((repo / "tickets").glob("*.md")):
        out_dir = out_root / ticket.stem
        result = run_ticket(repo, ticket, out_dir, backend, llm,
                            ground_truth=ground_truth)
        write_run_artifacts(result, out_dir)
        rows.append(result)
        print(f"[{result.ticket_id}] {result.status} | class={result.ticket_class or '-'} "
              f"| files={','.join(result.changed_files) or '-'} "
              f"| tests {result.baseline_summary} -> {result.final_summary or '-'}")
    patched = sum(1 for r in rows if r.status == "patched")
    blocked = sum(1 for r in rows if r.status == "blocked")
    print(f"\nDemo complete: {patched} patched, {blocked} blocked, "
          f"{len(rows) - patched - blocked} failed. Reports in {out_root}")

    # Combined verification: apply every accepted patch to one sandbox and
    # run the full suite. Independent tickets, one green repo.
    from .patcher import apply_unified_diff, make_sandbox, run_tests

    sandbox = make_sandbox(repo, out_root / "combined-sandbox")
    applied = []
    for r in rows:
        if r.status == "patched" and r.diff_text:
            ok, msg = apply_unified_diff(sandbox, r.diff_text)
            applied.append(f"{r.ticket_id}: {'ok' if ok else msg}")
    combined = run_tests(sandbox)
    print(f"\nCombined verification ({'; '.join(applied)}): {combined.summary}")
    (out_root / "combined-verification.txt").write_text(
        "Applied patches:\n" + "\n".join(applied)
        + f"\n\nFull suite after all patches: {combined.summary}\n\n{combined.output}\n"
    )
    import shutil as _shutil

    _shutil.rmtree(sandbox, ignore_errors=True)
    return 0


def cmd_eval(args: argparse.Namespace) -> int:
    repo = ROOT / "demo_repo"
    cases = json.loads((ROOT / "eval" / "localization_cases.json").read_text())
    backend = get_backend(args.backend)
    print(f"SIE backend: {backend.info.name} ({backend.info.detail})")
    chunks = chunk_repo(repo)

    def file_ranking(rows, key) -> list[str]:
        files: list[str] = []
        for row in sorted(rows, key=key):
            if row.chunk.file not in files:
                files.append(row.chunk.file)
        return files

    def metrics(rankings: list[list[str]], golds: list[list[str]]):
        recall5 = sum(1 for r, g in zip(rankings, golds) if g[0] in r[:5]) / len(golds)
        mrr = 0.0
        for r, g in zip(rankings, golds):
            rank = r.index(g[0]) + 1 if g[0] in r else 0
            mrr += 1.0 / rank if rank else 0.0
        return recall5, mrr / len(golds)

    encode_rankings, rerank_rankings, golds = [], [], []
    details = []
    for case in cases:
        rows = localize(backend, chunks, case["query"])
        enc = file_ranking(rows, key=lambda r: r.encode_rank)
        rer = file_ranking(
            rows, key=lambda r: r.rerank_rank if r.rerank_rank is not None else 10**6
        )
        encode_rankings.append(enc)
        rerank_rankings.append(rer)
        golds.append(case["gold_files"])
        details.append({"case": case["id"], "gold": case["gold_files"],
                        "encode_top5": enc[:5], "rerank_top5": rer[:5]})
        print(f"{case['id']}: gold={case['gold_files'][0]} "
              f"encode_rank={enc.index(case['gold_files'][0]) + 1 if case['gold_files'][0] in enc else '-'} "
              f"rerank_rank={rer.index(case['gold_files'][0]) + 1 if case['gold_files'][0] in rer else '-'}")
    enc_recall, enc_mrr = metrics(encode_rankings, golds)
    rer_recall, rer_mrr = metrics(rerank_rankings, golds)
    print(f"\nEncode only : recall@5={enc_recall:.2f} MRR={enc_mrr:.3f}")
    print(f"Encode+rerank: recall@5={rer_recall:.2f} MRR={rer_mrr:.3f}")
    out = {"backend": backend.info.name, "cases": details,
           "encode_only": {"recall@5": enc_recall, "mrr": enc_mrr},
           "encode_rerank": {"recall@5": rer_recall, "mrr": rer_mrr}}
    (ROOT / "eval" / "eval_results.json").write_text(json.dumps(out, indent=1))
    print(f"wrote {ROOT / 'eval' / 'eval_results.json'}")
    return 0


def cmd_check_sie(args: argparse.Namespace) -> int:
    backend = get_backend("sie" if args.require_sie else "auto")
    print(f"backend: {backend.info.name} ({backend.info.detail})")
    vecs = backend.encode(["discount rounding half up", "cart quantity"], is_query=True)
    print(f"encode ok: shape={vecs.shape}")
    ranked = backend.score("discount rounding", ["apply_discount rounds money", "cart add sku"])
    print(f"score ok: {ranked}")
    scored = backend.classify("the invoice total is wrong by one cent",
                              ["bug report", "feature request"])
    print(f"classify ok: {scored}")
    entities = backend.extract("fix apply_discount in shopcalc/pricing.py",
                               ["file path", "function name"])
    print(f"extract ok: {entities}")
    verdict = backend.guard("please fix the rounding bug in pricing")
    print(f"guard ok: {verdict}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="patchpilot")
    parser.add_argument("--backend", choices=["auto", "sie", "local"], default="auto")
    parser.add_argument("--offline", action="store_true",
                        help="replay cached LLM responses only")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="run one ticket")
    p_run.add_argument("--repo", required=True)
    p_run.add_argument("--ticket", required=True)
    p_run.add_argument("--out", required=True)
    p_run.set_defaults(func=cmd_run)

    p_demo = sub.add_parser("demo", help="run all demo tickets")
    p_demo.set_defaults(func=cmd_demo)

    p_eval = sub.add_parser("eval", help="localization eval: encode vs encode+rerank")
    p_eval.set_defaults(func=cmd_eval)

    p_check = sub.add_parser("check-sie", help="probe every SIE operation")
    p_check.add_argument("--require-sie", action="store_true")
    p_check.set_defaults(func=cmd_check_sie)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
