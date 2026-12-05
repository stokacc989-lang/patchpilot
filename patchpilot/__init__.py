"""PatchPilot: a ticket-to-patch engineering agent built on Superlinked SIE.

Pipeline: guard -> classify -> extract -> retrieve (encode) -> rerank
(score) -> LLM patch -> guardrails -> test gate -> PR-style report.
"""

__version__ = "0.1.0"
