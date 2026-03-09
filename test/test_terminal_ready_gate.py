from __future__ import annotations

from typing import Optional

from terminal import _wait_until_pane_ready_for_input


class _FakeClock:
    def __init__(self) -> None:
        self.now = 0.0

    def time(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.now += max(0.0, float(seconds))


class _FakeBackend:
    def __init__(self, *, titles: list[str], texts: list[str], alive: bool = True) -> None:
        self._titles = list(titles)
        self._texts = list(texts)
        self._alive = alive
        self._last_title = self._titles[-1] if self._titles else ""
        self._last_text = self._texts[-1] if self._texts else ""

    def is_alive(self, pane_id: str) -> bool:
        return self._alive

    def get_pane_title(self, pane_id: str) -> Optional[str]:
        if self._titles:
            self._last_title = self._titles.pop(0)
        return self._last_title

    def get_text(self, pane_id: str, lines: int = 20) -> Optional[str]:
        if self._texts:
            self._last_text = self._texts.pop(0)
        return self._last_text


def test_ready_gate_blocks_busy_claude_pane(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr("terminal.time.time", clock.time)
    monkeypatch.setattr("terminal.time.sleep", clock.sleep)

    backend = _FakeBackend(
        titles=["⠂ Claude Code", "⠂ Claude Code", "⠂ Claude Code"],
        texts=["", "", ""],
    )

    ok, reason = _wait_until_pane_ready_for_input(
        backend,
        "pane-1",
        timeout_s=0.5,
        settle_s=0.2,
        poll_s=0.25,
        lines=20,
    )

    assert ok is False
    assert reason == "busy_timeout"


def test_ready_gate_accepts_stable_idle_claude_pane(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr("terminal.time.time", clock.time)
    monkeypatch.setattr("terminal.time.sleep", clock.sleep)

    backend = _FakeBackend(
        titles=["◇ Claude Code", "◇ Claude Code", "◇ Claude Code"],
        texts=["等待输入", "等待输入", "等待输入"],
    )

    ok, reason = _wait_until_pane_ready_for_input(
        backend,
        "pane-1",
        timeout_s=1.0,
        settle_s=0.2,
        poll_s=0.2,
        lines=20,
    )

    assert ok is True
    assert reason == "stable_idle"


def test_ready_gate_allows_when_probe_signals_unavailable(monkeypatch) -> None:
    clock = _FakeClock()
    monkeypatch.setattr("terminal.time.time", clock.time)
    monkeypatch.setattr("terminal.time.sleep", clock.sleep)

    backend = _FakeBackend(titles=[""], texts=[""])

    ok, reason = _wait_until_pane_ready_for_input(
        backend,
        "pane-1",
        timeout_s=1.0,
        settle_s=0.2,
        poll_s=0.2,
        lines=20,
    )

    assert ok is True
    assert reason == "no_probe_signal"
