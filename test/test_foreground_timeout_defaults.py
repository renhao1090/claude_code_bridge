from __future__ import annotations

import importlib.util
from importlib.machinery import SourceFileLoader
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent


def _load_script_module(script_name: str):
    script_path = ROOT / "bin" / script_name
    loader = SourceFileLoader(f"test_{script_name.replace('-', '_')}", str(script_path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    assert spec is not None
    module = importlib.util.module_from_spec(spec)
    loader.exec_module(module)
    return module


def test_ask_foreground_defaults_to_300_seconds(monkeypatch) -> None:
    module = _load_script_module("ask")
    captured: dict[str, object] = {}

    def _send(provider: str, message: str, timeout: float, no_wrap: bool, caller: str, notify_completion: bool) -> int:
        captured["provider"] = provider
        captured["message"] = message
        captured["timeout"] = timeout
        captured["no_wrap"] = no_wrap
        captured["caller"] = caller
        captured["notify_completion"] = notify_completion
        return 0

    monkeypatch.delenv("CCB_SYNC_TIMEOUT", raising=False)
    monkeypatch.setattr(module, "_use_unified_daemon", lambda: True)
    monkeypatch.setattr(module, "_require_caller", lambda: "codex")
    monkeypatch.setattr(module, "_send_via_unified_daemon", _send)

    exit_code = module.main(["ask", "claude", "--foreground", "继续执行"])

    assert exit_code == 0
    assert captured["provider"] == "claude"
    assert captured["timeout"] == 300.0


def test_lask_parse_defaults_to_300_seconds(monkeypatch) -> None:
    module = _load_script_module("lask")
    monkeypatch.delenv("CCB_SYNC_TIMEOUT", raising=False)

    _, timeout, message, *_ = module._parse_args(["lask", "继续执行"])

    assert timeout == 300.0
    assert message == "继续执行"


def test_cask_parse_defaults_to_300_seconds(monkeypatch) -> None:
    module = _load_script_module("cask")
    monkeypatch.delenv("CCB_SYNC_TIMEOUT", raising=False)

    _, timeout, message, *_ = module._parse_args(["cask", "继续执行"])

    assert timeout == 300.0
    assert message == "继续执行"


def test_oask_parse_defaults_to_300_seconds(monkeypatch) -> None:
    module = _load_script_module("oask")
    monkeypatch.delenv("CCB_SYNC_TIMEOUT", raising=False)

    _, timeout, message, *_ = module._parse_args(["oask", "继续执行"])

    assert timeout == 300.0
    assert message == "继续执行"


def test_dask_defaults_to_300_seconds(monkeypatch) -> None:
    module = _load_script_module("dask")
    captured: dict[str, object] = {}

    def _try_daemon_request(spec, work_dir: str, message: str, timeout: float, quiet: bool, state_file, output_path=None):
        captured["timeout"] = timeout
        captured["message"] = message
        return "ok", 0

    monkeypatch.delenv("CCB_SYNC_TIMEOUT", raising=False)
    monkeypatch.setattr(module, "resolve_work_dir_with_registry", lambda *args, **kwargs: (".", None))
    monkeypatch.setattr(module, "try_daemon_request", _try_daemon_request)

    exit_code = module.main(["dask", "继续执行"])

    assert exit_code == 0
    assert captured["timeout"] == 300.0
    assert captured["message"] == "继续执行"


def test_gask_defaults_to_300_seconds(monkeypatch) -> None:
    module = _load_script_module("gask")
    captured: dict[str, object] = {}

    def _daemon_request_with_retries(work_dir: str, message: str, timeout: float, quiet: bool, output_path=None):
        captured["timeout"] = timeout
        captured["message"] = message
        return "ok", 0

    monkeypatch.delenv("CCB_SYNC_TIMEOUT", raising=False)
    monkeypatch.setattr(module, "resolve_work_dir_with_registry", lambda *args, **kwargs: (".", None))
    monkeypatch.setattr(module, "_daemon_request_with_retries", _daemon_request_with_retries)

    exit_code = module.main(["gask", "继续执行"])

    assert exit_code == 0
    assert captured["timeout"] == 300.0
    assert captured["message"] == "继续执行"
