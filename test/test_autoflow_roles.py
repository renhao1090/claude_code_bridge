from __future__ import annotations

import json
from pathlib import Path

from autoflow_roles import (
    DEFAULT_ROLE_CHAINS,
    DEFAULT_ROLES,
    build_roles_payload,
    merge_role_chains,
    merge_roles,
    normalize_roles_config,
    parse_cli_roles,
    parse_cli_roles_config,
    read_first_role,
    read_role_chain,
    read_roles_file,
    session_roles_path,
    write_roles_file,
)


def test_parse_cli_roles_supports_optional_disable() -> None:
    roles, errors = parse_cli_roles(
        [
            "designer=codex",
            "inspiration=off",
            "reviewer=claude",
            "executor=codex+opencode",
        ]
    )

    assert errors == []
    assert roles == {
        "designer": "codex",
        "inspiration": None,
        "reviewer": "claude",
        "executor": "codex+opencode",
    }


def test_default_roles_match_new_fallback_mapping() -> None:
    assert DEFAULT_ROLES == {
        "designer": "codex",
        "inspiration": "gemini",
        "reviewer": "gemini",
        "executor": "codex",
    }
    assert DEFAULT_ROLE_CHAINS == {
        "inspirations": ["gemini"],
        "reviewers": ["gemini"],
    }


def test_parse_cli_roles_rejects_invalid_executor() -> None:
    roles, errors = parse_cli_roles(["executor=claude"])

    assert roles == {}
    assert len(errors) == 1
    assert "invalid executor 'claude'" in errors[0]


def test_parse_cli_roles_config_accumulates_optional_role_chains() -> None:
    roles_config, errors = parse_cli_roles_config(
        [
            "designer=codex",
            "reviewer=gemini",
            "reviewer=claude",
            "inspiration=off",
            "inspiration=droid",
        ]
    )

    assert errors == []
    assert roles_config["designer"] == "codex"
    assert roles_config["reviewer"] == "gemini"
    assert roles_config["inspiration"] == "droid"
    assert roles_config["roleChains"] == {
        "reviewers": ["gemini", "claude"],
        "inspirations": ["droid"],
    }


def test_normalize_roles_config_supports_multi_provider_chains() -> None:
    roles_config, errors = normalize_roles_config(
        {
            "designer": "codex",
            "reviewers": ["gemini", "claude"],
            "inspirations": ["droid", "gemini"],
            "executor": "codex+opencode",
        },
        source="test roles",
    )

    assert errors == []
    assert roles_config == {
        "designer": "codex",
        "reviewer": "gemini",
        "inspiration": "droid",
        "executor": "codex+opencode",
        "roleChains": {
            "reviewers": ["gemini", "claude"],
            "inspirations": ["droid", "gemini"],
        },
    }


def test_read_first_role_prefers_session_file(tmp_path: Path) -> None:
    project_payload = build_roles_payload(
        {**DEFAULT_ROLES, "executor": "opencode"},
        sources={"designer": "default", "inspiration": "default", "reviewer": "default", "executor": "project"},
        cwd=tmp_path,
    )
    session_payload = build_roles_payload(
        {**DEFAULT_ROLES, "executor": "codex+opencode"},
        sources={"designer": "default", "inspiration": "default", "reviewer": "default", "executor": "session"},
        cwd=tmp_path,
    )

    write_roles_file(tmp_path / ".autoflow" / "roles.json", project_payload)
    write_roles_file(session_roles_path(tmp_path), session_payload)

    assert read_first_role(tmp_path, "executor") == "codex+opencode"
    assert read_roles_file(session_roles_path(tmp_path))["executor"] == "codex+opencode"


def test_read_role_chain_prefers_session_file(tmp_path: Path) -> None:
    project_payload = build_roles_payload(
        {**DEFAULT_ROLES, "reviewer": "gemini"},
        role_chains={"reviewers": ["gemini", "claude"], "inspirations": ["gemini"]},
        cwd=tmp_path,
    )
    session_payload = build_roles_payload(
        {**DEFAULT_ROLES, "reviewer": "droid"},
        role_chains={"reviewers": ["droid", "gemini"], "inspirations": ["droid"]},
        cwd=tmp_path,
    )

    write_roles_file(tmp_path / ".autoflow" / "roles.json", project_payload)
    write_roles_file(session_roles_path(tmp_path), session_payload)

    assert read_role_chain(tmp_path, "reviewer") == ["droid", "gemini"]
    assert read_role_chain(tmp_path, "reviewer", include_session=False) == ["gemini", "claude"]


def test_merge_roles_tracks_sources() -> None:
    resolved, sources = merge_roles(
        project_roles={"reviewer": "gemini"},
        config_roles={"designer": "codex"},
        cli_roles={"inspiration": None},
    )

    assert resolved["designer"] == "codex"
    assert resolved["reviewer"] == "gemini"
    assert resolved["inspiration"] is None
    assert resolved["executor"] == "codex"
    assert sources == {
        "designer": "config",
        "inspiration": "cli",
        "reviewer": "project",
        "executor": "default",
    }


def test_merge_role_chains_tracks_sources() -> None:
    resolved, sources = merge_role_chains(
        project_role_chains={"reviewers": ["gemini", "claude"]},
        config_role_chains={"inspirations": ["droid", "gemini"]},
        cli_role_chains={"reviewers": ["claude"]},
    )

    assert resolved == {
        "inspirations": ["droid", "gemini"],
        "reviewers": ["claude"],
    }
    assert sources == {
        "inspirations": "config",
        "reviewers": "cli",
    }
