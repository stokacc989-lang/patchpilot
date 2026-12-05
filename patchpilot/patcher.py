"""Sandbox patch application and test execution.

The agent never edits the user's repo in place. It copies the repo to a
sandbox, applies the candidate patch there, and runs the test suite.
Only a patch that passes the test gate (and guardrails) is reported.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path


@dataclass
class TestResult:
    passed: bool
    output: str
    summary: str
    failing: list[str] = None  # failing test ids, e.g. "tests/test_cart.py::test_x"

    def __post_init__(self):
        if self.failing is None:
            self.failing = []


def _run(cmd: list[str], cwd: Path, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout)


def make_sandbox(repo: Path, dest: Path) -> Path:
    """Copy ``repo`` to ``dest`` and commit a git baseline for diffing."""
    if dest.exists():
        shutil.rmtree(dest)
    shutil.copytree(
        repo, dest,
        ignore=shutil.ignore_patterns(".git", "__pycache__", ".pytest_cache"),
    )
    _run(["git", "init", "-q"], dest)
    _run(["git", "config", "user.email", "patchpilot@local"], dest)
    _run(["git", "config", "user.name", "PatchPilot"], dest)
    _run(["git", "add", "-A"], dest)
    _run(["git", "commit", "-q", "-m", "baseline"], dest)
    return dest


def reset_sandbox(sandbox: Path) -> None:
    _run(["git", "checkout", "--", "."], sandbox)
    _run(["git", "clean", "-fdq"], sandbox)


def apply_unified_diff(sandbox: Path, diff_text: str) -> tuple[bool, str]:
    """Apply a unified diff with git apply, falling back to patch(1)."""
    patch_file = sandbox / ".patchpilot.patch"
    patch_file.write_text(diff_text)
    proc = _run(["git", "apply", "--whitespace=fix", ".patchpilot.patch"], sandbox)
    if proc.returncode == 0:
        patch_file.unlink(missing_ok=True)
        return True, "git apply ok"
    proc2 = _run(["patch", "-p1", "--fuzz=3", "-i", ".patchpilot.patch"], sandbox)
    patch_file.unlink(missing_ok=True)
    if proc2.returncode == 0:
        return True, "patch(1) ok"
    return False, (proc.stderr + proc2.stderr)[-800:]


def apply_file_contents(sandbox: Path, files: dict[str, str]) -> None:
    """Fallback application path: write whole files (scope-checked earlier)."""
    for rel, content in files.items():
        target = sandbox / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content)


def git_diff(sandbox: Path) -> str:
    proc = _run(["git", "diff"], sandbox)
    return proc.stdout


def run_tests(sandbox: Path, timeout: int = 180) -> TestResult:
    """Run pytest in the sandbox; the sandbox is the working directory."""
    proc = _run(
        [sys.executable, "-m", "pytest", "-q", "-rf", "--no-header",
         "-p", "no:cacheprovider"],
        sandbox, timeout=timeout,
    )
    output = (proc.stdout + "\n" + proc.stderr).strip()
    summary_match = re.search(r"(\d+ failed[^\n]*|\d+ passed[^\n]*|no tests ran[^\n]*)", output)
    summary = summary_match.group(1) if summary_match else ""
    failing = re.findall(r"^FAILED (\S+)", output, re.MULTILINE)
    return TestResult(passed=proc.returncode == 0, output=output[-4000:],
                      summary=summary, failing=failing)


def extract_diff(llm_text: str) -> str | None:
    """Pull a unified diff out of an LLM reply (fenced or bare)."""
    fenced = re.search(r"```(?:diff|patch)?\s*\n(.*?)```", llm_text, re.DOTALL)
    candidate = fenced.group(1) if fenced else llm_text
    start = candidate.find("diff --git")
    if start == -1:
        start = candidate.find("--- a/")
    if start == -1:
        return None
    return candidate[start:].strip() + "\n"


def extract_file_contents(llm_text: str) -> dict[str, str]:
    """Pull ``### FILE: path`` + fenced-code blocks out of an LLM reply."""
    files: dict[str, str] = {}
    pattern = re.compile(
        r"###\s*FILE:\s*(\S+)\s*\n```(?:python)?\s*\n(.*?)```", re.DOTALL
    )
    for match in pattern.finditer(llm_text):
        files[match.group(1)] = match.group(2)
    return files
