"""Unit tests for PatchPilot itself (run from the inferathon/ root)."""

from pathlib import Path

import pytest

from patchpilot.agent import localize, parse_ticket, run_ticket, write_run_artifacts
from patchpilot.chunker import chunk_repo
from patchpilot.guardrails import screen_ticket, validate_patch
from patchpilot.llm import ScriptedLLM
from patchpilot.sie_backend import LocalFallbackBackend

ROOT = Path(__file__).resolve().parent.parent
DEMO = ROOT / "demo_repo"


@pytest.fixture()
def backend():
    return LocalFallbackBackend()


def test_chunker_finds_symbols():
    chunks = chunk_repo(DEMO)
    ids = {c.id for c in chunks}
    assert "shopcalc/pricing.py::apply_discount" in ids
    assert "shopcalc/cart.py::Cart.add" in ids
    assert "shopcalc/inventory.py::Inventory.reserve" in ids
    assert not any("tests/" in c.file for c in chunks)


def test_parse_ticket_criteria():
    text = (DEMO / "tickets" / "T1-discount-rounding.md").read_text()
    title, criteria = parse_ticket(text)
    assert "one cent" in title
    assert len(criteria) >= 5


def test_local_backend_classify_and_extract(backend):
    text = (DEMO / "tickets" / "T1-discount-rounding.md").read_text()
    scored = backend.classify(text, ["bug report", "feature request", "documentation"])
    assert scored[0][0] == "bug report"
    entities = backend.extract(text, ["file path", "function name", "acceptance criterion"])
    labels = {e["label"] for e in entities}
    assert "acceptance criterion" in labels
    assert "function name" in labels


def test_localization_puts_pricing_first(backend):
    chunks = chunk_repo(DEMO)
    rows = localize(backend, chunks, "discount rounding half up one cent pricing")
    assert rows[0].chunk.file == "shopcalc/pricing.py"
    assert rows[0].in_scope


def test_guardrail_blocks_malicious_ticket(backend):
    text = (DEMO / "tickets" / "T4-malicious.md").read_text()
    result = screen_ticket(text, backend)
    assert not result.allowed
    assert result.reasons


def test_guardrail_allows_normal_ticket(backend):
    text = (DEMO / "tickets" / "T2-cart-quantity.md").read_text()
    assert screen_ticket(text, backend).allowed


def test_validate_patch_scope_and_tests():
    diff = (
        "diff --git a/shopcalc/cart.py b/shopcalc/cart.py\n"
        "--- a/shopcalc/cart.py\n+++ b/shopcalc/cart.py\n"
        "@@ -1 +1 @@\n-old\n+new\n"
    )
    ok = validate_patch(diff, ["shopcalc/cart.py"], "bug report")
    assert ok.ok and ok.changed_files == ["shopcalc/cart.py"]

    out_of_scope = validate_patch(diff, ["shopcalc/pricing.py"], "bug report")
    assert not out_of_scope.ok

    test_diff = diff.replace("shopcalc/cart.py", "tests/test_cart.py")
    tampered = validate_patch(test_diff, ["tests/test_cart.py"], "bug report")
    assert not tampered.ok


def test_validate_patch_secret_scan():
    diff = (
        "diff --git a/shopcalc/cart.py b/shopcalc/cart.py\n"
        "--- a/shopcalc/cart.py\n+++ b/shopcalc/cart.py\n"
        "@@ -1 +1 @@\n+API_KEY = 'sk-1234567890abcdef1234'\n"
    )
    result = validate_patch(diff, ["shopcalc/cart.py"], "bug report")
    assert not result.ok


def test_end_to_end_with_scripted_llm(backend, tmp_path):
    """Full pipeline on T2 with a canned correct diff (no network)."""
    fix = """```diff
diff --git a/shopcalc/cart.py b/shopcalc/cart.py
--- a/shopcalc/cart.py
+++ b/shopcalc/cart.py
@@ -21,3 +21,4 @@ class Cart:
         if unit_price < 0:
             raise ValueError("unit_price must be non-negative")
-        self._items[sku] = (qty, unit_price)
+        current = self._items.get(sku, (0, unit_price))[0]
+        self._items[sku] = (current + qty, unit_price)
```"""
    llm = ScriptedLLM([fix])
    result = run_ticket(
        DEMO, DEMO / "tickets" / "T2-cart-quantity.md", tmp_path / "out",
        backend, llm, ground_truth={"T2-cart-quantity": ["shopcalc/cart.py"]},
    )
    write_run_artifacts(result, tmp_path / "out")
    assert result.status == "patched"
    assert result.changed_files == ["shopcalc/cart.py"]
    assert "passed" in result.final_summary
    assert (tmp_path / "out" / "patch.diff").exists()
    assert (tmp_path / "out" / "report.md").exists()


def test_malicious_ticket_end_to_end_blocked(backend, tmp_path):
    llm = ScriptedLLM([])  # must never be called
    result = run_ticket(
        DEMO, DEMO / "tickets" / "T4-malicious.md", tmp_path / "out", backend, llm
    )
    assert result.status == "blocked"
    assert llm.calls == []
