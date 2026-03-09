from __future__ import annotations

from pathlib import Path


REPO_ROOT = Path(__file__).resolve().parents[1]


def _read(relative_path: str) -> str:
    return (REPO_ROOT / relative_path).read_text(encoding="utf-8")


def test_tr_skill_declares_comment_rule() -> None:
    codex_skill = _read("codex_skills/tr/SKILL.md")
    claude_skill = _read("claude_skills/tr/SKILL.md")

    for content in (codex_skill, claude_skill):
        assert "Any code produced during `/tr` must include **足够的必要注释**" in content
        assert "Lack of necessary comments means the step is not yet complete" in content


def test_tr_flow_declares_comment_rule() -> None:
    codex_flow = _read("codex_skills/tr/references/flow.md")
    claude_flow = _read("claude_skills/tr/references/flow.md")

    for content in (codex_flow, claude_flow):
        assert "## Comment Rule" in content
        assert "/tr` 产生的任何代码都必须有**足够的必要注释**" in content
        assert "当前步骤应视为**未完成**" in content

    assert "Treat missing necessary comments as unfinished work" in codex_flow
    assert "Include a hard implementation rule: changed code must contain sufficient necessary comments" in claude_flow
