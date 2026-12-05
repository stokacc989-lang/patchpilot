"""AST-based code chunking for retrieval.

Each chunk is one retrievable unit: a function, a method, a class header,
or the module preamble. Chunk text carries its file and qualified symbol
so embeddings and rerankers see the same context a human would.
"""

from __future__ import annotations

import ast
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Chunk:
    file: str  # repo-relative path
    symbol: str  # qualified name, e.g. "Cart.add" or "<module>"
    start_line: int
    end_line: int
    text: str  # source with a context header, ready to embed

    @property
    def id(self) -> str:
        return f"{self.file}::{self.symbol}"


def _segment(source_lines: list[str], node: ast.AST) -> str:
    start = getattr(node, "lineno", 1) - 1
    end = getattr(node, "end_lineno", start + 1)
    return "".join(source_lines[start:end])


def chunk_file(path: Path, repo_root: Path) -> list[Chunk]:
    rel = str(path.relative_to(repo_root))
    source = path.read_text(encoding="utf-8", errors="replace")
    lines = source.splitlines(keepends=True)
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return [Chunk(rel, "<module>", 1, len(lines),
                      f"# file: {rel}\n# symbol: <module>\n{source}")]

    chunks: list[Chunk] = []

    def header(symbol: str) -> str:
        return f"# file: {rel}\n# symbol: {symbol}\n"

    # Module preamble: docstring + imports + top-level constants.
    preamble_nodes = [
        n for n in tree.body
        if not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    ]
    if preamble_nodes:
        text = "".join(_segment(lines, n) for n in preamble_nodes)
        if text.strip():
            chunks.append(Chunk(rel, "<module>", 1,
                                preamble_nodes[-1].end_lineno or 1,
                                header("<module>") + text))

    def visit(node: ast.AST, prefix: str = "") -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.ClassDef):
                qual = f"{prefix}{child.name}"
                doc = ast.get_docstring(child) or ""
                chunks.append(Chunk(
                    rel, qual, child.lineno, child.end_lineno or child.lineno,
                    header(qual) + f"class {child.name}:\n    \"\"\"{doc}\"\"\"\n"))
                visit(child, prefix=f"{qual}.")
            elif isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                qual = f"{prefix}{child.name}"
                chunks.append(Chunk(
                    rel, qual, child.lineno, child.end_lineno or child.lineno,
                    header(qual) + _segment(lines, child)))

    visit(tree)
    if not chunks:
        chunks.append(Chunk(rel, "<module>", 1, len(lines),
                            header("<module>") + source))
    return chunks


def chunk_repo(repo_root: Path, include_tests: bool = False) -> list[Chunk]:
    """Chunk every Python source file in the repo (tests excluded by default)."""
    chunks: list[Chunk] = []
    for path in sorted(repo_root.rglob("*.py")):
        rel_parts = path.relative_to(repo_root).parts
        if "__pycache__" in rel_parts:
            continue
        if not include_tests and ("tests" in rel_parts or path.name.startswith("test_")):
            continue
        chunks.extend(chunk_file(path, repo_root))
    return chunks
