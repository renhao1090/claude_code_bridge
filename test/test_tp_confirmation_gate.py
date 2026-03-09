from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import ModuleType


REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_module(name: str, relative_path: str) -> ModuleType:
    path = REPO_ROOT / relative_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _state_payload(plan_status: str) -> dict[str, object]:
    return {
        "taskName": "示例任务",
        "meta": {"planApproval": {"status": plan_status}},
        "objective": {"goal": "完成门禁", "nonGoals": [], "doneWhen": "门禁生效"},
        "context": {"repoType": "python", "keyFiles": ["README.md"], "background": "测试"},
        "constraints": [],
        "current": {"type": "step", "stepIndex": 1, "subIndex": None},
        "steps": [{"index": 1, "title": "步骤一", "status": "doing", "attempts": 0, "substeps": []}],
        "finalDone": ["完成"],
    }


def test_tp_draft_store_roundtrip_for_both_providers(tmp_path) -> None:
    payload = {
        "taskName": "示例任务",
        "goal": "先缓存再确认",
        "steps": ["步骤一", "步骤二"],
        "finalDone": ["全部完成"],
    }
    repo = tmp_path / "repo"
    repo.mkdir()
    cache_root = tmp_path / "cache"

    for name, relative_path in (
        ("codex_tp_draft_store", "codex_skills/tp/scripts/draft_store.py"),
        ("claude_tp_draft_store", "claude_skills/tp/scripts/draft_store.py"),
    ):
        module = _load_module(name, relative_path)
        saved = module.save_draft(repo, payload, cache_root=cache_root)
        assert saved["status"] == "ok"

        loaded = module.load_draft(repo, cache_root=cache_root)
        assert loaded is not None
        assert loaded["draft"] == payload

        status = module.draft_status(repo, cache_root=cache_root)
        assert status["exists"] is True
        assert status["taskName"] == "示例任务"
        assert status["goal"] == "先缓存再确认"

        cleared = module.clear_draft(repo, cache_root=cache_root)
        assert cleared["removed"] is True
        assert module.load_draft(repo, cache_root=cache_root) is None


def test_codex_autoloop_skips_unconfirmed_plan_and_retriggers_after_confirmation(
    monkeypatch,
    tmp_path,
) -> None:
    module = _load_module("codex_autoloop", "codex_skills/tr/scripts/autoloop.py")
    repo = tmp_path / "repo"
    ccb_dir = repo / ".ccb"
    ccb_dir.mkdir(parents=True)
    state_path = ccb_dir / "state.json"
    state_file = ccb_dir / "autoloop_state.json"

    state_file.write_text(
        json.dumps({"last_cursor": {"type": "step", "stepIndex": 1, "subIndex": None}, "last_trigger_ts": 0}),
        encoding="utf-8",
    )
    state_path.write_text(json.dumps(_state_payload("pending")) + "\n", encoding="utf-8")

    triggered: list[Path] = []
    monkeypatch.setattr(module, "_has_codex_session", lambda _repo: True)
    monkeypatch.setattr(module, "_trigger", lambda current_repo: triggered.append(current_repo))

    code, summary = module._run_once_locked(
        repo,
        state_path,
        state_file,
        cooldown_s=20,
        trigger_on_missing_state=False,
    )

    assert code == 0
    assert summary["status"] == "noop"
    assert summary["reason"] == "plan_unconfirmed"
    assert not triggered
    assert state_file.exists() is False

    state_path.write_text(json.dumps(_state_payload("confirmed")) + "\n", encoding="utf-8")

    code, summary = module._run_once_locked(
        repo,
        state_path,
        state_file,
        cooldown_s=20,
        trigger_on_missing_state=False,
    )

    assert code == 0
    assert summary["status"] == "triggered"
    assert summary["reason"] == "initial_state"
    assert triggered == [repo]


def test_claude_autoloop_skips_unconfirmed_plan_and_retriggers_after_confirmation(
    monkeypatch,
    tmp_path,
) -> None:
    module = _load_module("claude_autoloop", "claude_skills/tr/scripts/autoloop.py")
    repo = tmp_path / "repo"
    ccb_dir = repo / ".ccb"
    ccb_dir.mkdir(parents=True)
    state_path = ccb_dir / "state.json"
    state_file = ccb_dir / "autoloop_state.json"

    state_file.write_text(
        json.dumps({"last_cursor": {"type": "step", "stepIndex": 1, "subIndex": None}, "last_trigger_ts": 0}),
        encoding="utf-8",
    )
    state_path.write_text(json.dumps(_state_payload("pending")) + "\n", encoding="utf-8")

    triggered: list[bool] = []
    monkeypatch.setattr(module, "_get_pane_id", lambda _repo: "pane-1")
    monkeypatch.setattr(module, "get_context_percent", lambda _repo, context_limit=200_000: 0)
    monkeypatch.setattr(module, "_trigger", lambda _repo, *, do_clear=False: triggered.append(do_clear))

    code, summary = module._run_once_locked(
        repo,
        state_path,
        state_file,
        threshold=85,
        context_limit=200_000,
        trigger_on_missing_state=False,
        cooldown_s=20,
    )

    assert code == 0
    assert summary["status"] == "noop"
    assert summary["reason"] == "plan_unconfirmed"
    assert not triggered
    assert state_file.exists() is False

    state_path.write_text(json.dumps(_state_payload("confirmed")) + "\n", encoding="utf-8")

    code, summary = module._run_once_locked(
        repo,
        state_path,
        state_file,
        threshold=85,
        context_limit=200_000,
        trigger_on_missing_state=False,
        cooldown_s=20,
    )

    assert code == 0
    assert summary["status"] == "triggered"
    assert summary["reason"] == "initial_state"
    assert triggered == [False]
