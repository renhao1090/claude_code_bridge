#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

try:
    import fcntl
except ImportError:
    # Windows has no fcntl; in that case we fall back to a best-effort single-process lock.
    fcntl = None  # type: ignore[assignment]


@dataclass(frozen=True)
class Cursor:
    # A compact snapshot of `.ccb/state.json.current`, used to detect real workflow progress.
    type: str
    step_index: int | None
    sub_index: int | None

    @classmethod
    def from_state(cls, state: dict[str, Any]) -> "Cursor":
        current = state.get("current") if isinstance(state.get("current"), dict) else {}
        return cls(
            type=str(current.get("type") or "none"),
            step_index=_as_int(current.get("stepIndex")),
            sub_index=_as_int(current.get("subIndex")),
        )

    def to_json(self) -> dict[str, Any]:
        return {"type": self.type, "stepIndex": self.step_index, "subIndex": self.sub_index}


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.strip().isdigit():
        return int(value.strip())
    return None


def _load_json(path: Path) -> dict[str, Any] | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except Exception:
        return None


def _atomic_write_json(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _has_remaining_work(state: dict[str, Any]) -> bool:
    return Cursor.from_state(state).type != "none"


def _plan_approval_status(state: dict[str, Any]) -> str:
    meta = state.get("meta") if isinstance(state.get("meta"), dict) else {}
    approval = meta.get("planApproval") if isinstance(meta.get("planApproval"), dict) else {}
    return str(approval.get("status") or "").strip().lower()


def _clear_cached_state(path: Path) -> None:
    try:
        path.unlink()
    except FileNotFoundError:
        return


def _has_codex_session(repo: Path) -> bool:
    if os.environ.get("CODEX_PANE_ID"):
        return True
    # Accept both the current `.ccb/` location and older compatibility locations.
    for candidate in (
        repo / ".ccb" / ".codex-session",
        repo / ".ccb_config" / ".codex-session",
        repo / ".codex-session",
    ):
        payload = _load_json(candidate)
        if isinstance(payload, dict) and payload.get("pane_id"):
            return True
        if candidate.is_file():
            return True
    return False


def _ask_codex(repo: Path, text: str) -> None:
    ask_path = shutil.which("ask") or str(Path.home() / ".local" / "bin" / "ask")
    env = dict(os.environ)
    # Mark autoloop-triggered `/tr` runs so downstream tooling can distinguish them from user-typed commands.
    env["CCB_CALLER"] = "autoloop"
    proc = subprocess.run(
        [ask_path, "codex", "--no-wrap", "--foreground", text],
        cwd=str(repo),
        env=env,
        check=False,
        capture_output=True,
        timeout=120,
    )
    if proc.returncode != 0:
        stderr = proc.stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(stderr or "ask codex failed")


def _trigger(repo: Path) -> None:
    _ask_codex(repo, "/tr")


@contextmanager
def _locked(lock_path: Path) -> Iterator[None]:
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+", encoding="utf-8") as handle:
        if fcntl is not None:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield
        finally:
            if fcntl is not None:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _run_once_locked(
    repo: Path,
    state_path: Path,
    state_file: Path,
    *,
    cooldown_s: int,
    trigger_on_missing_state: bool,
) -> tuple[int, dict[str, Any]]:
    state = _load_json(state_path)
    if state is None:
        if trigger_on_missing_state:
            return 0, {"status": "noop", "reason": "no state.json"}
        return 0, {"status": "noop", "reason": "missing_state"}

    approval_status = _plan_approval_status(state)
    if approval_status and approval_status not in {"confirmed", "approved"}:
        # Drop any stale autoloop cursor so the confirmed write triggers even if it keeps
        # the same `current` pointer as a previously cached task.
        _clear_cached_state(state_file)
        return 0, {"status": "noop", "reason": "plan_unconfirmed", "planApprovalStatus": approval_status}

    if not _has_codex_session(repo):
        return 1, {"status": "fail", "reason": "no codex session (.codex-session/CODEX_PANE_ID missing)"}

    cursor = Cursor.from_state(state)
    # `autoloop_state.json` remembers the last cursor we already triggered for, so moving
    # from step 1 -> step 2 causes exactly one new `/tr`, not an infinite retrigger loop.
    cached = _load_json(state_file) or {}
    cached_cursor_raw = cached.get("last_cursor") if isinstance(cached.get("last_cursor"), dict) else {}
    cached_cursor = Cursor(
        type=str(cached_cursor_raw.get("type") or "none"),
        step_index=_as_int(cached_cursor_raw.get("stepIndex")),
        sub_index=_as_int(cached_cursor_raw.get("subIndex")),
    )
    last_trigger_ts = _as_int(cached.get("last_trigger_ts")) or 0
    now = int(time.time())

    if not _has_remaining_work(state):
        _atomic_write_json(
            state_file,
            {"last_cursor": cursor.to_json(), "task_complete": True, "last_trigger_ts": last_trigger_ts},
        )
        return 0, {"status": "noop", "reason": "task_complete", "cursor": cursor.to_json()}

    should_trigger = False
    reason = "cursor_unchanged"
    if not cached:
        should_trigger = True
        reason = "initial_state"
    elif cached_cursor != cursor:
        should_trigger = True
        reason = "cursor_changed"

    if should_trigger and last_trigger_ts and (now - last_trigger_ts) < cooldown_s:
        # Cooldown protects against double-triggers when finalize/split updates state rapidly.
        _atomic_write_json(
            state_file,
            {"last_cursor": cursor.to_json(), "task_complete": False, "last_trigger_ts": last_trigger_ts},
        )
        return 0, {"status": "noop", "reason": "cooldown", "cursor": cursor.to_json()}

    if should_trigger:
        _trigger(repo)
        _atomic_write_json(
            state_file,
            {"last_cursor": cursor.to_json(), "task_complete": False, "last_trigger_ts": now},
        )
        return 0, {"status": "triggered", "reason": reason, "cursor": cursor.to_json()}

    _atomic_write_json(
        state_file,
        {"last_cursor": cursor.to_json(), "task_complete": False, "last_trigger_ts": last_trigger_ts},
    )
    return 0, {"status": "noop", "reason": reason, "cursor": cursor.to_json()}


def run_once(
    repo: Path,
    state_path: Path,
    state_file: Path,
    lock_path: Path,
    *,
    cooldown_s: int,
    trigger_on_missing_state: bool,
) -> int:
    # The lock makes daemon mode and explicit `autoloop.sh once` share one decision path safely.
    with _locked(lock_path):
        code, summary = _run_once_locked(
            repo,
            state_path,
            state_file,
            cooldown_s=cooldown_s,
            trigger_on_missing_state=trigger_on_missing_state,
        )
    print(json.dumps(summary, ensure_ascii=False), flush=True)
    return code


def daemon(
    repo: Path,
    state_path: Path,
    state_file: Path,
    lock_path: Path,
    *,
    cooldown_s: int,
    poll_s: float,
) -> int:
    last_mtime: float | None = None
    while True:
        try:
            stat = state_path.stat()
        except FileNotFoundError:
            last_mtime = None
            time.sleep(poll_s)
            continue

        if last_mtime is None:
            # Trigger once when the daemon first sees a live state file, so fresh `/tp` tasks
            # can continue automatically without waiting for a second write.
            run_once(
                repo,
                state_path,
                state_file,
                lock_path,
                cooldown_s=cooldown_s,
                trigger_on_missing_state=False,
            )
            last_mtime = stat.st_mtime
            time.sleep(poll_s)
            continue

        if stat.st_mtime != last_mtime:
            last_mtime = stat.st_mtime
            run_once(
                repo,
                state_path,
                state_file,
                lock_path,
                cooldown_s=cooldown_s,
                trigger_on_missing_state=False,
            )
        time.sleep(poll_s)


def _resolve_repo_root(value: str | None) -> Path:
    if value:
        return Path(value).expanduser().resolve()
    return Path.cwd().resolve()


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="AutoFlow autoloop daemon: trigger /tr when state advances")
    parser.add_argument("--repo-root", help="AutoFlow project root directory (default: current working directory)")
    parser.add_argument("--once", action="store_true", help="Run a single evaluation/trigger")
    parser.add_argument("--cooldown", type=int, default=20, help="Minimum seconds between triggers")
    parser.add_argument("--poll", type=float, default=0.5, help="Poll interval seconds (daemon mode)")
    args = parser.parse_args(argv)

    repo = _resolve_repo_root(args.repo_root)
    state_path = repo / ".ccb" / "state.json"
    state_file = repo / ".ccb" / "autoloop_state.json"
    lock_path = repo / ".ccb" / "autoloop.lock"

    if args.once:
        return run_once(
            repo,
            state_path,
            state_file,
            lock_path,
            cooldown_s=args.cooldown,
            trigger_on_missing_state=True,
        )
    return daemon(
        repo,
        state_path,
        state_file,
        lock_path,
        cooldown_s=args.cooldown,
        poll_s=args.poll,
    )


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
