from __future__ import annotations

import importlib.util
import json
from importlib.machinery import SourceFileLoader
from pathlib import Path
from types import SimpleNamespace


def _load_ccb_module() -> object:
    repo_root = Path(__file__).resolve().parents[1]
    ccb_path = repo_root / "ccb"
    loader = SourceFileLoader("ccb_script_runtime_roles", str(ccb_path))
    spec = importlib.util.spec_from_loader("ccb_script_runtime_roles", loader)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def test_cmd_start_writes_and_cleans_session_roles(monkeypatch, tmp_path: Path) -> None:
    ccb = _load_ccb_module()
    monkeypatch.chdir(tmp_path)
    (tmp_path / ".ccb").mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("TMUX_PANE", "%0")
    monkeypatch.setattr(ccb, "detect_terminal", lambda: "tmux")

    captured: dict[str, object] = {}

    class _FakeLock:
        def __init__(self, *_args, **_kwargs) -> None:
            self.lock_file = tmp_path / ".ccb-lock"

        def try_acquire(self) -> bool:
            return True

        def release(self) -> None:
            return None

    class _FakeLauncher:
        def __init__(self, providers, resume=False, auto=False, cmd_config=None) -> None:
            captured["providers"] = list(providers)
            captured["resume"] = resume
            captured["auto"] = auto
            captured["cmd_config"] = cmd_config

        def run_up(self) -> int:
            roles_path = tmp_path / ".autoflow" / "roles.session.json"
            captured["session_exists_during_run"] = roles_path.exists()
            captured["payload"] = json.loads(roles_path.read_text(encoding="utf-8"))
            return 0

    monkeypatch.setattr(ccb, "ProviderLock", _FakeLock)
    monkeypatch.setattr(ccb, "AILauncher", _FakeLauncher)

    args = SimpleNamespace(
        providers=["codex"],
        resume=False,
        auto=False,
        role=[
            "designer=codex",
            "inspiration=off",
            "inspiration=droid",
            "reviewer=claude",
            "reviewer=gemini",
        ],
    )

    rc = ccb.cmd_start(args)

    assert rc == 0
    assert captured["providers"] == ["codex"]
    assert captured["session_exists_during_run"] is True
    payload = captured["payload"]
    assert payload["designer"] == "codex"
    assert payload["inspiration"] == "droid"
    assert payload["reviewer"] == "claude"
    assert payload["executor"] == "codex"
    assert payload["roleChains"] == {
        "inspirations": ["droid"],
        "reviewers": ["claude", "gemini"],
    }
    assert payload["_meta"]["sources"] == {
        "designer": "cli",
        "inspiration": "cli",
        "reviewer": "cli",
        "executor": "default",
    }
    assert payload["_meta"]["chainSources"] == {
        "inspirations": "cli",
        "reviewers": "cli",
    }
    assert not (tmp_path / ".autoflow" / "roles.session.json").exists()
