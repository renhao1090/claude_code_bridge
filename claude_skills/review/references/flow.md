# Review

Dual review by Claude (initial assessment) and a configurable cross-review provider (Codex by default).

## Modes

- `mode=step`: Review single step execution (used by /tr Step 7)
- `mode=task`: Review entire task completion (used by /tr Step 9.1)

## Input

| Field | step mode | task mode |
|-------|-----------|-----------|
| target | Step title | Task name |
| doneConditions | Step done conditions | Acceptance criteria |
| changedFiles | Files changed in step | All files changed |
| proof | Execution output | All step summaries |

## Execution Flow

### 0. Resolve Cross-Review Provider

Resolve the `reviewer` role using a five-layer lookup:

1. **`.ccb/state.json` task snapshot** (primary): If `meta.roles.reviewer` exists, use it first.
2. **`.autoflow/roles.session.json`**: Session-scoped runtime overrides written by `ccb` at startup.
3. **`.autoflow/roles.json`**: Project or global fallback overrides.
4. **Fallback role table**: Read the Role Assignment table in CLAUDE.md / AGENTS.md.
5. **Built-in default**: `gemini`

Implementation detail: Claude must not read repo files directly; request file reads via `/file-op` (`read_file`) and parse the JSON response.

### 0.5 Reviewer Stance

Assume the previous planner / implementer is a **junior contributor with a high mistake rate**.

- Review skeptically; do not trust self-reported completion or confidence
- Prefer concrete evidence from diffs, files, and test output over summaries
- Actively search for missed edge cases, flawed assumptions, regressions, and missing necessary comments
- If evidence is incomplete, prefer `FIX` over `PASS`

### 1. Claude Initial Assessment

Evaluate against done conditions / acceptance criteria:
- What was accomplished?
- Are all conditions met?
- Any issues or risks?
- Which parts are likely wrong because the author is inexperienced?

Preliminary verdict: **PASS** / **FIX** / **UNCERTAIN**

### 2. Cross-Review (Provider)

If provider is:
- `codex` → use `/ask codex`
- `gemini` → use `/ask gemini`
- `claude` → skip cross-review if Claude is already the current coordinator; otherwise use the Claude-equivalent cross-review route available in the current host
- `droid` / `opencode` → use `/ask <provider>` if mounted; otherwise skip with reason `provider_unavailable`

```
/ask <provider> "Cross-review:
Assume the previous developer / planner is a junior contributor with a high mistake rate.
Review skeptically. Do not trust claims of correctness, completeness, or testing without evidence.
Actively look for missed edge cases, regressions, invalid assumptions, and missing necessary comments.
If uncertain, return FIX instead of PASS.

Mode: [step|task]
Target: [step title / task name]
Conditions: [done conditions / acceptance]
Claude verdict: [PASS/FIX/UNCERTAIN] - [reason]

Your assessment:
1. Agree with Claude's verdict?
2. Issues Claude missed?
3. Final recommendation: PASS or FIX?

If FIX, list specific items (max 3).
Return JSON only."
```

### 3. Final Decision

| Claude | Cross-review | Result |
|--------|-------------|--------|
| PASS | PASS | → PASS (continue) |
| PASS | FIX | → FIX (Claude decides) |
| FIX | PASS | → FIX (merge items) |
| FIX | FIX | → FIX (merge items) |
| * | skipped | → Claude decides and records downgrade reason |
| UNCERTAIN | * | → Claude makes final call |

## Output Schema

```json
{
  "mode": "step|task",
  "target": "<step title or task name>",
  "crossReviewer": "codex|gemini",
  "verdict": "PASS|FIX|BLOCKED",
  "claudeAssessment": {
    "verdict": "PASS|FIX|UNCERTAIN",
    "reason": "<reason>"
  },
  "crossAssessment": {
    "verdict": "PASS|FIX",
    "agreedWithClaude": true,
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
- Code changes correct?
- No regressions introduced?

### task mode
- All acceptance criteria met?
- Gaps or missing pieces?
- Code quality issues?
- Documentation complete?
- Tests passing?

## Principles

1. **Unified schema**: Same output format for both modes
2. **Mode-specific prompts**: Different checklists per mode
3. **Traceable**: Full assessment captured for plan_log/report
