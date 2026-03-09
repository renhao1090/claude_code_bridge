from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_tp_invokes_all_plan_in_draft_only_mode() -> None:
    codex_flow = _read("codex_skills/tp/references/flow.md")
    claude_flow = _read("claude_skills/tp/references/flow.md")

    for content in (codex_flow, claude_flow):
        assert "MODE: draft_only" in content
        assert "CALLER: tp" in content
        assert "it must **not** write `plans/*`" in content
        assert "it must **not** modify implementation/source files" in content


def test_all_plan_flow_declares_zero_write_draft_mode() -> None:
    codex_flow = _read("codex_skills/all-plan/references/flow.md")
    claude_flow = _read("claude_skills/all-plan/references/flow.md")

    for content in (codex_flow, claude_flow):
        assert "MODE: draft_only" in content
        assert "**MUST NOT** write `plans/*`" in content
        assert "**MUST NOT** write `.ccb/*`" in content
        assert "**MUST NOT** edit implementation/source files" in content
        assert "PLAN DRAFT COMPLETE" in content
        assert "No implementation/source code was modified" in content
