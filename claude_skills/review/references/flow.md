# Review (Claude Version)

Mandatory review by Claude (initial assessment) plus an external cross-review chain (`reviewers`, falling back to `reviewer`, default `["gemini"]`).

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

### 0. Resolve Cross-Review Chain

Resolve the reviewer chain in this priority:

1. `.ccb/state.json` → `meta.roleChains.reviewers`, fallback `meta.roles.reviewer`
2. `.autoflow/roles.session.json` → `roleChains.reviewers`, fallback `reviewer`
3. `.autoflow/roles.json` → `roleChains.reviewers`, fallback `reviewer`
4. Role Assignment table from `CLAUDE.md` / `AGENTS.md` → wrap `reviewer` as a one-item chain
5. Built-in default: `["gemini"]`

Implementation detail:
- Claude must not read repo files directly
- Request file reads via `/file-op` (`read_file`) and parse the JSON response

Hard constraints:
- The resolved chain MUST contain at least one external reviewer
- Every resolved reviewer MUST be a non-Claude provider
- `reviewer=claude`, `null`, `off`, invalid values, or missing availability is a configuration / runtime failure for `/review`
- Dedupe repeated reviewers while preserving order
- Do not silently downgrade to Claude-only review or a shorter reviewer chain

### 0.5 Reviewer Stance

Assume the previous planner / implementer is a **junior contributor with a high mistake rate**.

- Review skeptically; do not trust self-reported completion or “looks fine” reasoning
- Prefer evidence from changed files, tests, and concrete behavior over intent
- Actively search for missed edge cases, hidden regressions, weak assumptions, and missing necessary comments
- If evidence is incomplete or confidence is low, prefer `FIX` over `PASS`

### 1. Claude Initial Assessment

Evaluate against `doneConditions` / acceptance criteria:
- What was completed?
- Are all conditions satisfied?
- What risks, regressions, or missing pieces remain?
- Are necessary comments present for non-obvious logic and maintenance-critical decisions?
- Which claims might be wrong because the author is likely inexperienced?

Preliminary verdict: `PASS` / `FIX` / `UNCERTAIN`

### 2. Cross-Review

Cross-review is REQUIRED for every reviewer in the resolved chain, in order.

For each reviewer in `crossReviewers`:
- `claude` → stop and return `BLOCKED` with reason `reviewer_is_claude`
- `codex` / `gemini` / `droid` / `opencode` → use a direct foreground `ask` call if the provider is available
- unavailable / disabled → stop and return `BLOCKED` with reason `provider_unavailable`

Recommended prompt:

```bash
CCB_CALLER=claude ask <provider> --foreground --timeout 300 <<'EOF'
请使用简体中文作答；如果必须返回 JSON，请保持 JSON 键名为英文，仅将自然语言内容写成中文。

Cross-review this work and return JSON only.
Assume the previous developer / planner is a junior contributor with a high mistake rate.
Review skeptically. Do not trust claims of completeness, correctness, or testing without evidence.
Actively look for missed edge cases, hidden regressions, invalid assumptions, and missing necessary comments.
Do not ask the user to run `/tr`, `/review`, or any other command. Complete the review now.
If uncertain, return `FIX`, not `PASS`.

Mode: [step|task]
Target: [step title or task name]
Conditions:
- [condition 1]
- [condition 2]
Changed files:
- [path]
Claude verdict: [PASS|FIX|UNCERTAIN] - [reason]
Proof:
[execution notes / task summary]

Return:
{
  "verdict": "PASS|FIX",
  "agreedWithClaude": true,
  "missedIssues": ["..."],
  "fixItems": ["..."]
}
EOF
```

Hard constraint:
- JSON-only external review MUST still use wrapped `ask`
- Do NOT add `--no-wrap` unless this flow explicitly requires raw transport for that step

Capture each valid JSON reply into `crossAssessments[]` with its reviewer name.

If any review response fails to parse, stop and return `BLOCKED` with reason `invalid_response`.

When reviewing, treat missing necessary comments as a real quality issue when:
- the code introduces non-obvious control flow or state transitions
- an invariant, workaround, or compatibility path is not self-evident
- a future maintainer would likely need to read surrounding history to understand intent

### 3. Final Decision

Aggregate the external chain first:

- `crossVerdict = PASS` only if every `crossAssessments[i].verdict == PASS`
- `crossVerdict = FIX` if any reviewer returns `FIX`
- `crossVerdict = BLOCKED` if any reviewer response is missing / invalid

Final decision:

| Claude | Cross-review chain | Result |
|--------|--------------------|--------|
| PASS | PASS | → PASS |
| PASS | FIX | → FIX |
| FIX | PASS | → FIX |
| FIX | FIX | → FIX |
| UNCERTAIN | PASS | → Claude makes the final call |
| UNCERTAIN | FIX | → FIX |

Merge fix items from Claude and every external assessment, deduplicate, and keep at most 3 user-actionable items.

If Step 2 did not produce a valid external review payload for every reviewer, the final verdict is `BLOCKED`, not `PASS`.

## Output Schema

```json
{
  "mode": "step|task",
  "target": "<step title or task name>",
  "crossReviewers": ["codex|gemini|droid|opencode"],
  "verdict": "PASS|FIX|BLOCKED",
  "claudeAssessment": {
    "verdict": "PASS|FIX|UNCERTAIN",
    "reason": "<reason>"
  },
  "crossAssessments": [
    {
      "reviewer": "codex|gemini|droid|opencode",
      "verdict": "PASS|FIX|null",
      "agreedWithClaude": true,
      "skipped": false,
      "skipReason": null,
      "missedIssues": ["<issue>"],
      "fixItems": ["<item>"]
    }
  ],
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
- External reviewer JSON captured successfully for every configured reviewer?

### task mode
- All acceptance criteria met?
- Remaining gaps or deferred work called out?
- Code quality acceptable?
- Documentation / report complete?
- Final verification credible?
- Necessary comments added in maintenance-sensitive areas?
- External reviewer JSON captured successfully for every configured reviewer?

## Principles

1. **Mandatory external review chain**: no finalize without valid non-Claude cross-review from every configured reviewer
2. **Binary output**: Final verdict is `PASS`, `FIX`, or `BLOCKED`
3. **Traceable**: Keep enough detail for `.ccb/plan_log.md` and final reports
4. **No silent downgrade**: unavailable / invalid cross-review must block the task
5. **Maintainable output**: missing necessary comments should be called out during review
