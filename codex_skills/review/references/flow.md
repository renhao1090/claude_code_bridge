# Review (Codex Version)

Mandatory dual review by Codex (initial assessment) and an external cross-review provider (`reviewer` role, default `gemini`).

## Modes

- `mode=step`: Review a single step execution (used by `/tr`)
- `mode=task`: Review an entire task completion (used by `/tr` final review)

## Input

| Field | step mode | task mode |
|-------|-----------|-----------|
| target | Step title | Task name |
| doneConditions | Step done conditions | Acceptance criteria |
| changedFiles | Files changed in the step | All files changed |
| proof | Execution notes / test results | Task summary / review notes |

## Execution Flow

### 0. Resolve Cross-Review Provider

Resolve the `reviewer` role using this priority:

1. `.ccb/state.json` → `meta.roles.reviewer`
2. `.autoflow/roles.session.json`
3. `.autoflow/roles.json`
4. Role Assignment table from `AGENTS.md` / `CLAUDE.md`
5. Built-in default: `gemini`

Codex may read these files directly.

Hard constraint:
- The resolved `reviewer` MUST be a non-Codex provider
- `reviewer=codex`, `null`, `off`, or missing availability is a configuration / runtime failure for `/review`
- Do not silently downgrade to Codex-only review

### 1. Codex Initial Assessment

Evaluate against `doneConditions` / acceptance criteria:
- What was completed?
- Are all conditions satisfied?
- What risks, regressions, or missing pieces remain?
- Are necessary comments present for non-obvious logic and maintenance-critical decisions?

Preliminary verdict: `PASS` / `FIX` / `UNCERTAIN`

### 2. Cross-Review

Cross-review is REQUIRED.

If the resolved reviewer is:
- `codex` → stop and return `BLOCKED` with reason `reviewer_is_codex`
- `gemini` / `claude` / `droid` / `opencode` → use a direct foreground `ask` call if the provider is available
- unavailable / disabled → stop and return `BLOCKED` with reason `provider_unavailable`

Recommended prompt:

```bash
CCB_CALLER=codex ask <provider> --foreground <<'EOF'
请使用简体中文作答；如果必须返回 JSON，请保持 JSON 键名为英文，仅将自然语言内容写成中文。

Cross-review this work and return JSON only.

Mode: [step|task]
Target: [step title or task name]
Conditions:
- [condition 1]
- [condition 2]
Changed files:
- [path]
Codex verdict: [PASS|FIX|UNCERTAIN] - [reason]
Proof:
[execution notes / task summary]

Return:
{
  "verdict": "PASS|FIX",
  "agreedWithCodex": true,
  "missedIssues": ["..."],
  "fixItems": ["..."]
}
EOF
```

If parsing fails, stop and return `BLOCKED` with reason `invalid_response`.

When reviewing, treat missing necessary comments as a real quality issue when:
- the code introduces non-obvious control flow or state transitions
- an invariant, workaround, or compatibility path is not self-evident
- a future maintainer would likely need to read surrounding history to understand intent

### 3. Final Decision

| Codex | Cross-review | Result |
|-------|--------------|--------|
| PASS | PASS | → PASS |
| PASS | FIX | → FIX |
| FIX | PASS | → FIX |
| FIX | FIX | → FIX |
| UNCERTAIN | * | → Codex makes the final call |

Merge fix items from both assessments, deduplicate, and keep at most 3 user-actionable items.

If Step 2 did not produce a valid external review payload, the final verdict is `BLOCKED`, not `PASS`.

## Output Schema

```json
{
  "mode": "step|task",
  "target": "<step title or task name>",
  "crossReviewer": "gemini|claude|droid|opencode|codex|null",
  "verdict": "PASS|FIX|BLOCKED",
  "codexAssessment": {
    "verdict": "PASS|FIX|UNCERTAIN",
    "reason": "<reason>"
  },
  "crossAssessment": {
    "verdict": "PASS|FIX|null",
    "agreedWithCodex": true,
    "skipped": false,
    "skipReason": null,
    "missedIssues": ["<issue>"],
    "fixItems": ["<item>"]
  },
  "finalDecision": {
    "verdict": "PASS|FIX|BLOCKED",
    "reason": "<reason>",
    "fixItems": ["<if FIX>"]
  }
}
```

## Mode-Specific Checklist

### step mode
- Done conditions satisfied?
- Code changes correct and scoped?
- Tests appropriate for the change?
- No obvious regressions introduced?
- Necessary comments present for non-obvious logic?
- External reviewer JSON captured successfully?

### task mode
- All acceptance criteria met?
- Remaining gaps or deferred work called out?
- Code quality acceptable?
- Documentation / report complete?
- Final verification credible?
- Necessary comments added in maintenance-sensitive areas?
- External reviewer JSON captured successfully?

## Principles

1. **Mandatory external review**: no finalize without a valid non-Codex cross-review
2. **Binary output**: Final verdict is `PASS`, `FIX`, or `BLOCKED`
3. **Traceable**: Keep enough detail for `.ccb/plan_log.md` and final reports
4. **No silent downgrade**: unavailable / invalid cross-review must block the task
5. **Maintainable output**: missing necessary comments should be called out during review
