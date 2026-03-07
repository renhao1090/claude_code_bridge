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
ROLE_CHAIN_KEYS = {
    "inspiration": "inspirations",
    "reviewer": "reviewers",
}
CHAIN_ROLE_KEYS = {plural: role for role, plural in ROLE_CHAIN_KEYS.items()}
DEFAULT_ROLES: dict[str, str | None] = {
    "designer": "codex",
    "inspiration": "gemini",
    "reviewer": "gemini",
    "executor": "codex",
}
DEFAULT_ROLE_CHAINS: dict[str, list[str]] = {
    plural: [DEFAULT_ROLES[role]] if DEFAULT_ROLES[role] is not None else []
    for role, plural in ROLE_CHAIN_KEYS.items()
}
ROLES_SCHEMA_VERSION = 1
SESSION_ROLES_FILENAME = "roles.session.json"
PROJECT_ROLES_FILENAME = "roles.json"


def _normalize_text(raw: object) -> str:
    return str(raw).strip().lower()


def _find_mapping_value(mapping: Mapping, key_name: str) -> tuple[bool, object]:
    normalized_key = _normalize_text(key_name)
    for key, value in mapping.items():
        if _normalize_text(key) == normalized_key:
            return True, value
    return False, None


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


def normalize_role_chain_value(role: str, raw: object, *, source: str) -> tuple[list[str], list[str]]:
    if role not in OPTIONAL_ROLES:
        return [], [f"{source}: role '{role}' does not support multiple providers"]

    if raw is None:
        return [], []

    values: list[object]
    if isinstance(raw, (list, tuple)):
        values = list(raw)
    else:
        values = [raw]

    normalized: list[str] = []
    errors: list[str] = []
    seen: set[str] = set()
    for item in values:
        resolved, error = normalize_role_value(role, item, source=source)
        if error:
            if _normalize_text(item) in DISABLED_ROLE_VALUES:
                continue
            errors.append(error)
            continue
        if resolved is None or resolved in seen:
            continue
        seen.add(resolved)
        normalized.append(resolved)
    return normalized, errors


def _extract_roles_mapping(raw: object) -> Mapping | None:
    if not isinstance(raw, Mapping):
        return None
    has_nested, nested = _find_mapping_value(raw, "roles")
    if has_nested and isinstance(nested, Mapping):
        return nested
    return raw


def _extract_role_chains_mapping(raw_roles: Mapping) -> Mapping:
    has_nested, nested = _find_mapping_value(raw_roles, "roleChains")
    if has_nested and isinstance(nested, Mapping):
        return nested
    return raw_roles


def normalize_role_chains(raw: object, *, source: str) -> tuple[dict[str, list[str]], list[str]]:
    raw_roles = _extract_roles_mapping(raw)
    if raw_roles is None:
        if raw is None:
            return {}, []
        return {}, [f"{source}: roles must be a JSON object"]

    chain_source = _extract_role_chains_mapping(raw_roles)
    normalized: dict[str, list[str]] = {}
    errors: list[str] = []

    present_chain_keys = {
        _normalize_text(key)
        for key in chain_source.keys()
        if _normalize_text(key) in CHAIN_ROLE_KEYS
    }

    for plural_key, role in CHAIN_ROLE_KEYS.items():
        has_chain_value, chain_value = _find_mapping_value(chain_source, plural_key)
        if has_chain_value or plural_key in present_chain_keys:
            chain, chain_errors = normalize_role_chain_value(role, chain_value, source=f"{source}: {plural_key}")
            normalized[plural_key] = chain
            errors.extend(chain_errors)
            continue

        has_role_value, raw_value = _find_mapping_value(raw_roles, role)
        if has_role_value:
            resolved, error = normalize_role_value(role, raw_value, source=source)
            if error:
                errors.append(error)
                continue
            normalized[plural_key] = [resolved] if resolved is not None else []

    return normalized, errors


def normalize_roles_config(raw: object, *, source: str) -> tuple[dict[str, object], list[str]]:
    roles, role_errors = normalize_roles(raw, source=source)
    role_chains, chain_errors = normalize_role_chains(raw, source=source)
    errors = list(dict.fromkeys([*role_errors, *chain_errors]))
    if role_chains:
        for role, plural_key in ROLE_CHAIN_KEYS.items():
            if plural_key in role_chains:
                roles[role] = role_chains[plural_key][0] if role_chains[plural_key] else None
        roles["roleChains"] = role_chains
    return roles, errors


def normalize_roles(raw: object, *, source: str) -> tuple[dict[str, str | None], list[str]]:
    if raw is None:
        return {}, []
    raw_roles = _extract_roles_mapping(raw)
    if raw_roles is None:
        return {}, [f"{source}: roles must be a JSON object"]

    normalized: dict[str, str | None] = {}
    errors: list[str] = []
    for key, value in raw_roles.items():
        role = _normalize_text(key)
        if role in CHAIN_ROLE_KEYS or role == "rolechains":
            continue
        if role not in ROLE_NAMES:
            errors.append(f"{source}: unsupported role '{key}'")
            continue
        resolved, error = normalize_role_value(role, value, source=source)
        if error:
            errors.append(error)
            continue
        normalized[role] = resolved

    role_chains, chain_errors = normalize_role_chains(raw, source=source)
    errors.extend(chain_errors)
    for role, plural_key in ROLE_CHAIN_KEYS.items():
        if plural_key not in role_chains:
            continue
        normalized[role] = role_chains[plural_key][0] if role_chains[plural_key] else None
    return normalized, errors


def parse_cli_roles_config(values: list[str]) -> tuple[dict[str, object], list[str]]:
    roles: dict[str, str | None] = {}
    role_chains: dict[str, list[str]] = {}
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
            if role in OPTIONAL_ROLES:
                plural_key = ROLE_CHAIN_KEYS[role]
                chain = role_chains.setdefault(plural_key, [])
                if resolved is None:
                    chain.clear()
                    roles[role] = None
                    continue
                if resolved not in chain:
                    chain.append(resolved)
                roles[role] = chain[0]
                continue
            roles[role] = resolved

    payload: dict[str, object] = dict(roles)
    if role_chains:
        payload["roleChains"] = role_chains
    return payload, errors


def parse_cli_roles(values: list[str]) -> tuple[dict[str, str | None], list[str]]:
    roles_config, errors = parse_cli_roles_config(values)
    return {
        role: roles_config.get(role)
        for role in ROLE_NAMES
        if role in roles_config
    }, errors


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
    mapping = _extract_roles_mapping(data)
    if mapping is None:
        return {}
    payload: dict[str, object] = {}
    for role in ROLE_NAMES:
        has_role, role_value = _find_mapping_value(mapping, role)
        if has_role:
            payload[role] = role_value
    chain_mapping = _extract_role_chains_mapping(mapping)
    chains: dict[str, object] = {}
    for plural_key in CHAIN_ROLE_KEYS:
        has_chain, chain_value = _find_mapping_value(chain_mapping, plural_key)
        if has_chain:
            chains[plural_key] = chain_value
    if chains:
        payload["roleChains"] = chains
    return payload


def read_roles_config_file(path: Path) -> dict[str, object] | None:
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
    roles_config, errors = normalize_roles_config(_extract_roles_obj(data), source=str(path))
    if errors:
        return None
    return roles_config


def read_roles_file(path: Path) -> dict[str, str | None] | None:
    roles_config = read_roles_config_file(path)
    if not roles_config:
        return None
    return {role: roles_config.get(role) for role in ROLE_NAMES if role in roles_config}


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


def read_role_chain(work_dir: Path, role: str, *, include_session: bool = True) -> list[str]:
    plural_key = ROLE_CHAIN_KEYS.get(role)
    if plural_key is None:
        value = read_first_role(work_dir, role, include_session=include_session)
        return [value] if value is not None else []

    candidates = active_roles_candidates(work_dir) if include_session else project_roles_candidates(work_dir)
    for path in candidates:
        if not path.exists():
            continue
        roles_config = read_roles_config_file(path)
        if not roles_config:
            continue
        role_chains = roles_config.get("roleChains")
        if isinstance(role_chains, Mapping) and plural_key in role_chains:
            raw_chain = role_chains.get(plural_key)
            if isinstance(raw_chain, list):
                return [str(item) for item in raw_chain]
        if role in roles_config:
            value = roles_config.get(role)
            return [value] if value is not None else []
    return []


def read_project_roles(work_dir: Path) -> dict[str, str | None]:
    for path in project_roles_candidates(work_dir):
        if not path.exists():
            continue
        roles = read_roles_file(path)
        if roles:
            return roles
    return {}


def read_project_role_chains(work_dir: Path) -> dict[str, list[str]]:
    for path in project_roles_candidates(work_dir):
        if not path.exists():
            continue
        roles_config = read_roles_config_file(path)
        if not roles_config:
            continue
        role_chains = roles_config.get("roleChains")
        if isinstance(role_chains, Mapping):
            return {
                plural_key: list(chain)
                for plural_key, chain in role_chains.items()
                if plural_key in CHAIN_ROLE_KEYS and isinstance(chain, list)
            }
    return {}


def extract_role_chains(raw_roles: Mapping[str, object] | None) -> dict[str, list[str]]:
    if not raw_roles:
        return {}
    role_chains, _errors = normalize_role_chains(raw_roles, source="roles")
    return role_chains


def merge_role_chains(
    *,
    defaults: Mapping[str, list[str]] | None = None,
    doc_role_chains: Mapping[str, list[str]] | None = None,
    project_role_chains: Mapping[str, list[str]] | None = None,
    config_role_chains: Mapping[str, list[str]] | None = None,
    cli_role_chains: Mapping[str, list[str]] | None = None,
) -> tuple[dict[str, list[str]], dict[str, str]]:
    resolved = {key: list(value) for key, value in (defaults or DEFAULT_ROLE_CHAINS).items()}
    sources = {key: "default" for key in ROLE_CHAIN_KEYS.values()}

    for source_name, role_chains in (
        ("doc", doc_role_chains),
        ("project", project_role_chains),
        ("config", config_role_chains),
        ("cli", cli_role_chains),
    ):
        if not role_chains:
            continue
        for plural_key in ROLE_CHAIN_KEYS.values():
            if plural_key not in role_chains:
                continue
            resolved[plural_key] = list(role_chains[plural_key])
            sources[plural_key] = source_name

    return resolved, sources


def build_roles_payload(
    resolved_roles: Mapping[str, str | None],
    *,
    role_chains: Mapping[str, list[str]] | None = None,
    sources: Mapping[str, str] | None = None,
    chain_sources: Mapping[str, str] | None = None,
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
    payload["roleChains"] = {
        plural_key: list(
            role_chains.get(plural_key) if role_chains and plural_key in role_chains else (
                [resolved_roles.get(role)] if resolved_roles.get(role) is not None else []
            )
        )
        for role, plural_key in ROLE_CHAIN_KEYS.items()
    }

    meta: dict[str, object] = {
        "optionalRoles": sorted(OPTIONAL_ROLES),
    }
    if sources:
        meta["sources"] = {role: sources.get(role, "default") for role in ROLE_NAMES}
    if chain_sources:
        meta["chainSources"] = {
            plural_key: chain_sources.get(plural_key, "default")
            for plural_key in ROLE_CHAIN_KEYS.values()
        }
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
