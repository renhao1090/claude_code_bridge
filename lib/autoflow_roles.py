from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Mapping


ROLE_NAMES = ("designer", "inspiration", "reviewer", "executor")
OPTIONAL_ROLES = frozenset({"inspiration", "reviewer"})
ROLE_PROVIDERS = frozenset({"claude", "codex", "gemini", "droid", "opencode"})
EXECUTOR_VALUES = frozenset({"codex", "opencode", "codex+opencode"})
DISABLED_ROLE_VALUES = frozenset({"off", "none", "null", "disabled", "disable"})
DEFAULT_ROLES: dict[str, str | None] = {
    "designer": "codex",
    "inspiration": "gemini",
    "reviewer": "gemini",
    "executor": "codex",
}
ROLES_SCHEMA_VERSION = 1
SESSION_ROLES_FILENAME = "roles.session.json"
PROJECT_ROLES_FILENAME = "roles.json"


def _normalize_text(raw: object) -> str:
    return str(raw).strip().lower()


def normalize_role_value(role: str, raw: object, *, source: str) -> tuple[str | None, str | None]:
    if role not in ROLE_NAMES:
        return None, f"{source}: unsupported role '{role}'"

    if raw is None:
        if role in OPTIONAL_ROLES:
            return None, None
        return None, f"{source}: role '{role}' cannot be null"

    value = _normalize_text(raw)
    if not value:
        return None, f"{source}: role '{role}' cannot be empty"

    if value in DISABLED_ROLE_VALUES:
        if role in OPTIONAL_ROLES:
            return None, None
        return None, f"{source}: role '{role}' cannot be disabled"

    if role == "executor":
        if value not in EXECUTOR_VALUES:
            allowed = ", ".join(sorted(EXECUTOR_VALUES))
            return None, f"{source}: invalid executor '{value}' (allowed: {allowed})"
        return value, None

    if value not in ROLE_PROVIDERS:
        allowed = ", ".join(sorted(ROLE_PROVIDERS))
        return None, f"{source}: invalid provider '{value}' for role '{role}' (allowed: {allowed})"
    return value, None


def normalize_roles(raw: object, *, source: str) -> tuple[dict[str, str | None], list[str]]:
    if raw is None:
        return {}, []
    if not isinstance(raw, Mapping):
        return {}, [f"{source}: roles must be a JSON object"]

    normalized: dict[str, str | None] = {}
    errors: list[str] = []
    for key, value in raw.items():
        role = _normalize_text(key)
        if role not in ROLE_NAMES:
            errors.append(f"{source}: unsupported role '{key}'")
            continue
        resolved, error = normalize_role_value(role, value, source=source)
        if error:
            errors.append(error)
            continue
        normalized[role] = resolved
    return normalized, errors


def parse_cli_roles(values: list[str]) -> tuple[dict[str, str | None], list[str]]:
    roles: dict[str, str | None] = {}
    errors: list[str] = []

    for raw_item in values or []:
        item = str(raw_item).strip()
        if not item:
            continue
        parts = [part.strip() for part in item.split(",") if part.strip()]
        for part in parts:
            if "=" not in part:
                errors.append(f"CLI --role '{part}': expected ROLE=VALUE")
                continue
            role_name, raw_value = part.split("=", 1)
            role = _normalize_text(role_name)
            resolved, error = normalize_role_value(role, raw_value, source=f"CLI --role '{part}'")
            if error:
                errors.append(error)
                continue
            roles[role] = resolved

    return roles, errors


def merge_roles(
    *,
    defaults: Mapping[str, str | None] | None = None,
    doc_roles: Mapping[str, str | None] | None = None,
    project_roles: Mapping[str, str | None] | None = None,
    config_roles: Mapping[str, str | None] | None = None,
    cli_roles: Mapping[str, str | None] | None = None,
) -> tuple[dict[str, str | None], dict[str, str]]:
    resolved = dict(defaults or DEFAULT_ROLES)
    sources = {role: "default" for role in ROLE_NAMES}

    for source_name, role_map in (
        ("doc", doc_roles),
        ("project", project_roles),
        ("config", config_roles),
        ("cli", cli_roles),
    ):
        if not role_map:
            continue
        for role in ROLE_NAMES:
            if role not in role_map:
                continue
            resolved[role] = role_map[role]
            sources[role] = source_name

    return resolved, sources


def session_roles_path(work_dir: Path) -> Path:
    return Path(work_dir) / ".autoflow" / SESSION_ROLES_FILENAME


def project_roles_path(work_dir: Path) -> Path:
    return Path(work_dir) / ".autoflow" / PROJECT_ROLES_FILENAME


def global_roles_paths() -> list[Path]:
    candidates = [Path.home() / ".config" / "ccb" / PROJECT_ROLES_FILENAME]
    xdg_config = (os.environ.get("XDG_CONFIG_HOME") or "").strip()
    if xdg_config:
        candidates.append(Path(xdg_config) / "ccb" / PROJECT_ROLES_FILENAME)
    if os.name == "nt":
        appdata = (os.environ.get("APPDATA") or "").strip()
        if appdata:
            candidates.append(Path(appdata) / "ccb" / PROJECT_ROLES_FILENAME)
        localappdata = (os.environ.get("LOCALAPPDATA") or "").strip()
        if localappdata:
            candidates.append(Path(localappdata) / "ccb" / PROJECT_ROLES_FILENAME)
    return candidates


def active_roles_candidates(work_dir: Path) -> list[Path]:
    return [session_roles_path(work_dir), project_roles_path(work_dir), *global_roles_paths()]


def project_roles_candidates(work_dir: Path) -> list[Path]:
    return [project_roles_path(work_dir), *global_roles_paths()]


def _extract_roles_obj(data: object) -> object:
    if not isinstance(data, Mapping):
        return {}
    nested = data.get("roles")
    if isinstance(nested, Mapping):
        return {role: nested.get(role) for role in ROLE_NAMES if role in nested}
    return {role: data.get(role) for role in ROLE_NAMES if role in data}


def read_roles_file(path: Path) -> dict[str, str | None] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None
    if not isinstance(data, Mapping):
        return None
    if data.get("enabled") is not True:
        return None
    if data.get("schemaVersion") != ROLES_SCHEMA_VERSION:
        return None
    roles, errors = normalize_roles(_extract_roles_obj(data), source=str(path))
    if errors:
        return None
    return roles


def read_first_role(work_dir: Path, role: str, *, include_session: bool = True) -> str | None:
    candidates = active_roles_candidates(work_dir) if include_session else project_roles_candidates(work_dir)
    for path in candidates:
        if not path.exists():
            continue
        roles = read_roles_file(path)
        if not roles or role not in roles:
            continue
        return roles[role]
    return None


def read_project_roles(work_dir: Path) -> dict[str, str | None]:
    for path in project_roles_candidates(work_dir):
        if not path.exists():
            continue
        roles = read_roles_file(path)
        if roles:
            return roles
    return {}


def build_roles_payload(
    resolved_roles: Mapping[str, str | None],
    *,
    sources: Mapping[str, str] | None = None,
    cwd: Path | None = None,
    started_providers: list[str] | None = None,
    label: str | None = None,
) -> dict:
    payload: dict[str, object] = {
        "schemaVersion": ROLES_SCHEMA_VERSION,
        "enabled": True,
    }
    for role in ROLE_NAMES:
        payload[role] = resolved_roles.get(role)

    meta: dict[str, object] = {
        "optionalRoles": sorted(OPTIONAL_ROLES),
    }
    if sources:
        meta["sources"] = {role: sources.get(role, "default") for role in ROLE_NAMES}
    if cwd is not None:
        meta["cwd"] = str(Path(cwd).resolve())
    if started_providers:
        meta["startedProviders"] = list(started_providers)
    if label:
        meta["name"] = label
    payload["_meta"] = meta
    return payload


def write_roles_file(path: Path, payload: Mapping[str, object]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def write_session_roles(work_dir: Path, payload: Mapping[str, object]) -> Path:
    return write_roles_file(session_roles_path(work_dir), payload)


def remove_session_roles(work_dir: Path) -> None:
    path = session_roles_path(work_dir)
    try:
        path.unlink()
    except FileNotFoundError:
        return
    except Exception:
        return

    try:
        autoflow_dir = path.parent
        if autoflow_dir.is_dir() and not any(autoflow_dir.iterdir()):
            autoflow_dir.rmdir()
    except Exception:
        pass
