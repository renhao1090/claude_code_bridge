from __future__ import annotations

import json
import threading
from types import SimpleNamespace

from askd.adapters.base import ProviderRequest, ProviderResult, QueuedTask, should_notify_completion
from askd.adapters.claude import ClaudeAdapter
from askd.adapters.gemini import GeminiAdapter
from askd.no_wrap import (
    NoWrapCompletionTracker,
    is_valid_json_payload,
    normalize_json_only_reply,
    should_accept_nowrap_reply,
)
from askd.daemon import UnifiedAskDaemon


def test_should_notify_completion_respects_request_flag() -> None:
    req = ProviderRequest(
        client_id="client-1",
        work_dir=".",
        timeout_s=1.0,
        quiet=False,
        message="hello",
        caller="claude",
        notify_completion=False,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="req-1",
        done_event=threading.Event(),
    )

    assert should_notify_completion(req, task) is False


def test_should_notify_completion_skips_cancelled_tasks() -> None:
    req = ProviderRequest(
        client_id="client-1",
        work_dir=".",
        timeout_s=1.0,
        quiet=False,
        message="hello",
        caller="claude",
        notify_completion=True,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="req-1",
        done_event=threading.Event(),
        cancelled=True,
    )

    assert should_notify_completion(req, task) is False


def test_unified_daemon_parses_notify_completion_flag() -> None:
    daemon = UnifiedAskDaemon()

    class _DummyRegistry:
        def get(self, provider_key: str) -> object | None:
            return object() if provider_key == "codex" else None

    captured: dict[str, object] = {}

    class _DoneEvent:
        def wait(self, timeout: float | None = None) -> bool:
            return True

        def is_set(self) -> bool:
            return True

    class _Task:
        def __init__(self, request: ProviderRequest) -> None:
            self.request = request
            self.req_id = "req-1"
            self.done_event = _DoneEvent()
            self.result = ProviderResult(
                exit_code=0,
                reply="ok",
                req_id="req-1",
                session_key="codex:test",
                done_seen=True,
            )

    def _submit(provider_key: str, request: ProviderRequest) -> _Task:
        captured["provider"] = provider_key
        captured["request"] = request
        return _Task(request)

    daemon.registry = _DummyRegistry()
    daemon.pool.submit = _submit  # type: ignore[method-assign]

    response = daemon._handle_request(
        {
            "id": "client-1",
            "provider": "codex",
            "caller": "claude",
            "work_dir": ".",
            "message": "/tr",
            "notify_completion": False,
        }
    )

    assert response["exit_code"] == 0
    assert captured["provider"] == "codex"
    request = captured["request"]
    assert isinstance(request, ProviderRequest)
    assert request.notify_completion is False


class _FakeClaudeBackend:
    def __init__(self) -> None:
        self.sent: list[tuple[str, str]] = []

    def is_alive(self, pane_id: str) -> bool:
        return True

    def send_text(self, pane_id: str, text: str) -> None:
        self.sent.append((pane_id, text))


class _FakeClaudeLogReader:
    def __init__(self, batches: list[list[tuple[str, str]]], session_path: object = "session.jsonl") -> None:
        self._batches = list(batches)
        self._session_path = session_path

    def wait_for_events(self, state: dict, timeout: float) -> tuple[list[tuple[str, str]], dict]:
        if self._batches:
            return self._batches.pop(0), state
        return [], state

    def current_session_path(self) -> object:
        return self._session_path


def test_claude_nowrap_accepts_valid_json_without_protocol_markers(monkeypatch) -> None:
    monkeypatch.setattr("askd.adapters.claude._write_log", lambda line: None)

    adapter = ClaudeAdapter()
    req = ProviderRequest(
        client_id="client-1",
        work_dir=".",
        timeout_s=1.0,
        quiet=False,
        message="Return JSON only.",
        caller="codex",
        no_wrap=True,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="req-1",
        done_event=threading.Event(),
        cancel_event=threading.Event(),
    )
    session = SimpleNamespace(work_dir=".")
    log_reader = _FakeClaudeLogReader([[("assistant", '{"verdict":"PASS","fixItems":[]}')]])

    result = adapter._wait_for_response(
        task,
        session,
        "claude:test",
        0,
        log_reader,
        {},
        _FakeClaudeBackend(),
        "pane-1",
    )

    assert result.exit_code == 0
    assert result.done_seen is True
    assert json.loads(result.reply) == {"verdict": "PASS", "fixItems": []}


def test_claude_nowrap_accepts_stable_plaintext_reply_after_idle(monkeypatch) -> None:
    monkeypatch.setattr("askd.adapters.claude._write_log", lambda line: None)
    monkeypatch.setenv("CCB_LASKD_NO_WRAP_IDLE_TIMEOUT", "0")

    adapter = ClaudeAdapter()
    req = ProviderRequest(
        client_id="client-1",
        work_dir=".",
        timeout_s=1.0,
        quiet=False,
        message="/tr",
        caller="autoloop",
        no_wrap=True,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="req-2",
        done_event=threading.Event(),
        cancel_event=threading.Event(),
    )
    session = SimpleNamespace(work_dir=".")
    log_reader = _FakeClaudeLogReader([[("assistant", "已完成本轮评审")], []])

    result = adapter._wait_for_response(
        task,
        session,
        "claude:test",
        0,
        log_reader,
        {},
        _FakeClaudeBackend(),
        "pane-1",
    )

    assert result.exit_code == 0
    assert result.done_seen is True
    assert result.reply == "已完成本轮评审"


def test_claude_nowrap_normalizes_repairable_json_reply(monkeypatch) -> None:
    monkeypatch.setattr("askd.adapters.claude._write_log", lambda line: None)

    adapter = ClaudeAdapter()
    req = ProviderRequest(
        client_id="client-1",
        work_dir=".",
        timeout_s=1.0,
        quiet=False,
        message="Cross-review this work and return JSON only.",
        caller="codex",
        no_wrap=True,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="req-9",
        done_event=threading.Event(),
        cancel_event=threading.Event(),
    )
    session = SimpleNamespace(work_dir=".")
    broken = """{"verdict":"FIX","agreedWithCodex":false,"missedIssues":["_build_overview_metric_cards 的"当前筛选平均人均完成单量"计算语义错误：
第二行"],"fixItems":["补测试"]}"""
    log_reader = _FakeClaudeLogReader([[("assistant", broken)]])

    result = adapter._wait_for_response(
        task,
        session,
        "claude:test",
        0,
        log_reader,
        {},
        _FakeClaudeBackend(),
        "pane-1",
    )

    assert result.exit_code == 0
    assert result.done_seen is True
    assert is_valid_json_payload(result.reply) is True
    parsed = json.loads(result.reply)
    assert '\"当前筛选平均人均完成单量\"' in parsed["missedIssues"][0]


def test_claude_wrapped_reply_recovers_from_deadline_tail_scan(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("askd.adapters.claude._write_log", lambda line: None)
    session_path = tmp_path / "claude-session.jsonl"
    session_path.write_text("", encoding="utf-8")
    req_id = "20260310-000000-001-123-1"

    rebound_batches = [[("assistant", f"CCB_BEGIN: {req_id}\n已拿到首次结果\nCCB_DONE: {req_id}")]]

    def _rebound_reader(*args, **kwargs) -> _FakeClaudeLogReader:
        return _FakeClaudeLogReader(rebound_batches, session_path=session_path)

    monkeypatch.setattr("askd.adapters.claude.ClaudeLogReader", _rebound_reader)

    adapter = ClaudeAdapter()
    req = ProviderRequest(
        client_id="client-1",
        work_dir=str(tmp_path),
        timeout_s=0.1,
        quiet=False,
        message="Please review this change.",
        caller="codex",
        no_wrap=False,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id=req_id,
        done_event=threading.Event(),
        cancel_event=threading.Event(),
    )
    session = SimpleNamespace(work_dir=str(tmp_path))
    log_reader = _FakeClaudeLogReader([[]], session_path=session_path)

    result = adapter._wait_for_response(
        task,
        session,
        "claude:test",
        0,
        log_reader,
        {},
        _FakeClaudeBackend(),
        "pane-1",
        deadline=0.0,
    )

    assert result.exit_code == 0
    assert result.done_seen is True
    assert result.reply == "已拿到首次结果"
    assert result.fallback_scan is True


def test_claude_handle_task_blocks_when_pane_not_ready(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("askd.adapters.claude._write_log", lambda line: None)

    class _ReadyBlockingBackend(_FakeClaudeBackend):
        def wait_until_ready_for_input(self, pane_id: str, **kwargs) -> tuple[bool, str]:
            return False, "busy_timeout"

    blocked_backend = _ReadyBlockingBackend()

    session = SimpleNamespace(
        work_dir=str(tmp_path),
        data={},
        claude_session_path=None,
        ensure_pane=lambda: (True, "pane-1"),
    )

    class _Reader:
        def __init__(self, work_dir: object) -> None:
            self.work_dir = work_dir

        def capture_state(self) -> dict:
            return {}

    monkeypatch.setattr("askd.adapters.claude.load_project_session", lambda work_dir: session)
    monkeypatch.setattr("askd.adapters.claude.get_backend_for_session", lambda data: blocked_backend)
    monkeypatch.setattr("askd.adapters.claude.ClaudeLogReader", _Reader)
    monkeypatch.setattr("askd.adapters.claude.compute_session_key", lambda session: "claude:test")

    adapter = ClaudeAdapter()
    req = ProviderRequest(
        client_id="client-1",
        work_dir=str(tmp_path),
        timeout_s=10.0,
        quiet=False,
        message="继续执行",
        caller="codex",
        notify_completion=False,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="20260310-000000-002-123-2",
        done_event=threading.Event(),
        cancel_event=threading.Event(),
    )

    result = adapter.handle_task(task)

    assert result.exit_code == 1
    assert "still busy before sending the next prompt" in result.reply
    assert blocked_backend.sent == []


def test_nowrap_json_detection_accepts_fenced_json() -> None:
    assert is_valid_json_payload('```json\n{"ok": true}\n```') is True
    assert should_accept_nowrap_reply("Return JSON only.", '```json\n{"ok": true}\n```') is True


def test_nowrap_tracker_does_not_idle_complete_invalid_json_only_reply() -> None:
    tracker = NoWrapCompletionTracker("Return JSON only.", idle_timeout_s=0.0)

    assert tracker.observe("not json", now=1.0) is False
    assert tracker.observe("not json", now=2.0) is False


def test_nowrap_tracker_idle_completes_plaintext_reply() -> None:
    tracker = NoWrapCompletionTracker("/tr", idle_timeout_s=0.0)

    assert tracker.observe("继续执行", now=1.0) is False
    assert tracker.observe("继续执行", now=2.0) is True


def test_normalize_json_only_reply_repairs_unescaped_quotes_and_newlines() -> None:
    raw = """{
  "verdict":"FIX",
  "agreedWithCodex":false,
  "missedIssues":["_build_overview_metric_cards 的"当前筛选平均人均完成单量"计算语义错误：
第二行"],
  "fixItems":["补测试"]
}"""

    normalized = normalize_json_only_reply("Cross-review this work and return JSON only.", raw)

    assert normalized is not None
    parsed = json.loads(normalized)
    assert '\"当前筛选平均人均完成单量\"' in parsed["missedIssues"][0]
    assert "第二行" in parsed["missedIssues"][0]
    assert is_valid_json_payload(normalized) is True


def test_gemini_nowrap_sends_raw_prompt_and_accepts_valid_json(monkeypatch) -> None:
    sent: dict[str, str] = {}

    class _FakeGeminiSession:
        work_dir = "."
        data: dict[str, str] = {}
        gemini_session_path = None

        def ensure_pane(self) -> tuple[bool, str]:
            return True, "pane-1"

    class _FakeGeminiBackend:
        def send_text(self, pane_id: str, prompt: str) -> None:
            sent["pane_id"] = pane_id
            sent["prompt"] = prompt

        def is_alive(self, pane_id: str) -> bool:
            return True

    class _FakeGeminiLogReader:
        def __init__(self, work_dir: object) -> None:
            self._replies = ['{"ok": true}']

        def capture_state(self) -> dict:
            return {}

        def wait_for_message(self, state: dict, timeout: float) -> tuple[str, dict]:
            if self._replies:
                return self._replies.pop(0), state
            return "", state

    monkeypatch.setattr("askd.adapters.gemini.load_project_session", lambda work_dir: _FakeGeminiSession())
    monkeypatch.setattr("askd.adapters.gemini.get_backend_for_session", lambda data: _FakeGeminiBackend())
    monkeypatch.setattr("askd.adapters.gemini.GeminiLogReader", _FakeGeminiLogReader)
    monkeypatch.setattr("askd.adapters.gemini._write_log", lambda line: None)
    monkeypatch.setattr("askd.adapters.gemini.notify_completion", lambda **kwargs: None)

    adapter = GeminiAdapter()
    req = ProviderRequest(
        client_id="client-1",
        work_dir=".",
        timeout_s=1.0,
        quiet=False,
        message='Return JSON only: {"ok": true}',
        caller="codex",
        no_wrap=True,
        notify_completion=False,
    )
    task = QueuedTask(
        request=req,
        created_ms=0,
        req_id="req-3",
        done_event=threading.Event(),
        cancel_event=threading.Event(),
    )

    result = adapter.handle_task(task)

    assert sent["pane_id"] == "pane-1"
    assert sent["prompt"] == 'Return JSON only: {"ok": true}'
    assert result.exit_code == 0
    assert result.done_seen is True
    assert result.reply == '{"ok": true}'
