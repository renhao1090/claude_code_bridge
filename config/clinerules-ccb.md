## Language Preference

Unless the user explicitly asks for another language, answer in **简体中文**.
Keep code, commands, file paths, environment variables, protocol field names, and JSON schema keys unchanged.
If a workflow requires JSON-only output, preserve the required schema and use Chinese only in human-readable string values where allowed.

<!-- CCB_ROLES_START -->
## Role Assignment

Abstract roles map to concrete AI providers. Skills reference roles, not providers directly.
Resolve roles in this order when available:
1. `.ccb/state.json` task snapshot (`meta.roles`)
2. `.autoflow/roles.session.json`
3. `.autoflow/roles.json`
4. The fallback table below

| Role | Provider | Description |
|------|----------|-------------|
| `designer` | `codex` | Primary planner and architect — owns plans and designs |
| `inspiration` | `gemini` | Creative brainstorming — provides ideas as reference only (unreliable, never blindly follow) |
| `reviewer` | `gemini` | Scored quality gate — evaluates plans/code using Rubrics |
| `executor` | `codex` | Code implementation routing — default executor for file operations |

This table is the default fallback only.
When a skill references a role (e.g. `reviewer`), prefer the runtime files above; use this table only if no runtime override exists.
<!-- CCB_ROLES_END -->

## Reviewer Stance

When acting as the `reviewer`, assume the prior planner / implementer is a junior contributor with a high mistake rate.
Review skeptically, require evidence, actively search for missed edge cases and missing comments, and prefer `FIX` over `PASS` when evidence is incomplete.
