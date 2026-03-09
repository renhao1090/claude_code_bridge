#!/usr/bin/env python3
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


SCHEMA_VERSION = 1


def _resolve_repo_root(value: str | None) -> Path:
    if value:
        return Path(value).expanduser().resolve()
    return Path.cwd().resolve()


def _cache_root() -> Path:
    override = os.environ.get("CCB_TP_DRAFT_ROOT", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path.home() / ".cache" / "ccb" / "tp_drafts"


def _project_key(repo_root: Path) -> str:
    return hashlib.sha256(str(repo_root).encode("utf-8")).hexdigest()


def _draft_path(repo_root: Path, *, cache_root: Path | None = None) -> Path:
    root = cache_root or _cache_root()
    return root / f"{_project_key(repo_root)}.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _load_json_from_stdin() -> dict[str, Any]:
    raw = sys.stdin.read()
    if not raw.strip():
        raise ValueError("stdin is empty")
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise ValueError("draft payload must be a JSON object")
    return payload


def _read_envelope(path: Path) -> dict[str, Any] | None:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid draft json: {exc}") from exc

    if not isinstance(payload, dict):
        raise ValueError("draft envelope must be a JSON object")
    return payload


def save_draft(repo_root: Path, draft: dict[str, Any], *, cache_root: Path | None = None) -> dict[str, Any]:
    path = _draft_path(repo_root, cache_root=cache_root)
    path.parent.mkdir(parents=True, exist_ok=True)
    saved_at = _now_iso()
    envelope = {
        "schemaVersion": SCHEMA_VERSION,
        "repoRoot": str(repo_root),
        "projectKey": _project_key(repo_root),
        "savedAt": saved_at,
        "draft": draft,
    }
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(envelope, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return {"status": "ok", "path": str(path), "projectKey": envelope["projectKey"], "savedAt": saved_at}


def load_draft(repo_root: Path, *, cache_root: Path | None = None) -> dict[str, Any] | None:
    return _read_envelope(_draft_path(repo_root, cache_root=cache_root))


def clear_draft(repo_root: Path, *, cache_root: Path | None = None) -> dict[str, Any]:
    path = _draft_path(repo_root, cache_root=cache_root)
    existed = path.exists()
    if existed:
        path.unlink()
    return {"status": "ok", "path": str(path), "removed": existed}


def draft_status(repo_root: Path, *, cache_root: Path | None = None) -> dict[str, Any]:
    path = _draft_path(repo_root, cache_root=cache_root)
    envelope = _read_envelope(path)
    if envelope is None:
        return {"status": "missing", "exists": False, "path": str(path)}

    draft = envelope.get("draft") if isinstance(envelope.get("draft"), dict) else {}
    task_name = str(draft.get("taskName") or "").strip()
    goal = str(draft.get("goal") or draft.get("objective", {}).get("goal") or "").strip() if isinstance(draft, dict) else ""
    return {
        "status": "ok",
        "exists": True,
        "path": str(path),
        "savedAt": envelope.get("savedAt"),
        "taskName": task_name,
        "goal": goal,
    }


def _emit(payload: dict[str, Any]) -> int:
    print(json.dumps(payload, ensure_ascii=False), flush=True)
    return 0


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Store or load a pending /tp draft outside .ccb/")
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in ("save", "load", "clear", "status"):
        sub = subparsers.add_parser(name)
        sub.add_argument("--repo-root", help="Project root for this draft (default: current working directory)")

    args = parser.parse_args(argv)
    repo_root = _resolve_repo_root(getattr(args, "repo_root", None))

    try:
        if args.command == "save":
            return _emit(save_draft(repo_root, _load_json_from_stdin()))
        if args.command == "load":
            payload = load_draft(repo_root)
            if payload is None:
                return _emit({"status": "missing", "exists": False, "path": str(_draft_path(repo_root))})
            return _emit(payload)
        if args.command == "clear":
            return _emit(clear_draft(repo_root))
        if args.command == "status":
            return _emit(draft_status(repo_root))
    except ValueError as exc:
        return _emit({"status": "fail", "reason": str(exc)})

    return _emit({"status": "fail", "reason": f"unknown command: {args.command}"})


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
