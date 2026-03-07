from __future__ import annotations

import json
from pathlib import Path

from ccb_start_config import load_start_config


def test_load_start_config_parses_roles(tmp_path: Path) -> None:
    config_dir = tmp_path / ".ccb"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "ccb.config").write_text(
        json.dumps(
            {
                "providers": ["codex", "gemini"],
                "roles": {
                    "designer": "codex",
                    "inspiration": None,
                    "reviewer": "claude",
                    "executor": "codex+opencode",
                },
            }
        ),
        encoding="utf-8",
    )

    config = load_start_config(tmp_path)

    assert config.errors == ()
    assert config.data["roles"] == {
        "designer": "codex",
        "inspiration": None,
        "reviewer": "claude",
        "executor": "codex+opencode",
        "roleChains": {
            "inspirations": [],
            "reviewers": ["claude"],
        },
    }


def test_load_start_config_parses_role_chains(tmp_path: Path) -> None:
    config_dir = tmp_path / ".ccb"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "ccb.config").write_text(
        json.dumps(
            {
                "providers": ["codex", "gemini", "claude"],
                "roles": {
                    "designer": "codex",
                    "reviewers": ["gemini", "claude"],
                    "inspirations": ["droid", "gemini"],
                    "executor": "codex",
                },
            }
        ),
        encoding="utf-8",
    )

    config = load_start_config(tmp_path)

    assert config.errors == ()
    assert config.data["roles"] == {
        "designer": "codex",
        "reviewer": "gemini",
        "inspiration": "droid",
        "executor": "codex",
        "roleChains": {
            "reviewers": ["gemini", "claude"],
            "inspirations": ["droid", "gemini"],
        },
    }


def test_load_start_config_reports_invalid_roles(tmp_path: Path) -> None:
    config_dir = tmp_path / ".ccb"
    config_dir.mkdir(parents=True, exist_ok=True)
    (config_dir / "ccb.config").write_text(
        json.dumps(
            {
                "providers": ["codex"],
                "roles": {
                    "executor": "claude",
                    "ghost": "codex",
                },
            }
        ),
        encoding="utf-8",
    )

    config = load_start_config(tmp_path)

    assert "invalid executor 'claude'" in " ".join(config.errors)
    assert "unsupported role 'ghost'" in " ".join(config.errors)
