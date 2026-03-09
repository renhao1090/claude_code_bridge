# AutoFlow Run (Codex Version)

Execute the current step while Codex coordinates implementation, review, testing, and state transitions.

**File formats**: See `~/.codex/skills/docs/formats.md`
**Protocol**: See `~/.codex/skills/docs/protocol.md`

## Language Rule

- Unless the user explicitly requests another language, all visible replies, progress updates, summaries, final handoff text, and visible reasoning notes in `/tr` MUST use **简体中文**
- Do not switch to English for execution summaries, step completion notices, blocker messages, or final review handoff text
- If a sub-step requires JSON-only output, keep JSON keys in English and use Chinese only in human-readable string values where allowed

## Comment Rule

- `/tr` 产生的任何代码都必须有**足够的必要注释**
- 注释应优先解释为什么这样做、关键约束、不变量、状态流转、边界条件、兼容性/降级原因、以及维护者不易直接看懂的意图
- 不要用注释重复显而易见的代码；但如果缺少说明会让 reviewer 或后续维护者需要重新推导逻辑，就必须补上
- 代码缺少必要注释时，当前步骤应视为**未完成**

---

## Execution Flow

**Auto-loop daemon**: only a **confirmed** `/tp` flow should try to start it via `bash ~/.codex/skills/tr/scripts/autoloop.sh start`. Draft-only `/tp` must not start it. `/tr` should assume it may already be running; finalize logic must not break it.

### 1. Sync Current State

Codex reads `.ccb/state.json` directly and performs preflight:

1. If the file is missing → show `No plan. Use /tp first.` and stop
2. If `meta.planApproval.status` exists and is not `"confirmed"` → show `Plan draft not confirmed. Use /tp confirm first.` and stop
3. Validate `current`
4. If `current.type == "none"` → task is already complete; jump to Final Review / Summary handling
5. Enforce attempt limit on the current step (default max 2)
6. If proceeding, increment `attempts` and persist back to `.ccb/state.json`
7. Build a compact `stepContext` for design:
   - current step title
   - current substep title (if any)
   - task goal
   - adjacent files / dependencies / constraints

If attempts are already exhausted:
- mark the current item `blocked`
- regenerate `.ccb/todo.md`
- append a `step_blocked` entry to `.ccb/plan_log.md`
- stop with an actionable reason

### 1.5 Resolve Roles

Resolve `designer`, `reviewer`, and `executor` with this order:

1. `.ccb/state.json` → `meta.roles`
2. `.autoflow/roles.session.json`
3. `.autoflow/roles.json`
4. Role Assignment table from `AGENTS.md` / `CLAUDE.md`
5. Built-in defaults: `designer=codex`, `reviewer=gemini`, `executor=codex`

If `meta.roleChains.reviewers` / `roleChains.reviewers` or `meta.roleChains.inspirations` / `roleChains.inspirations` exist, treat the singular `reviewer` / `inspiration` as the first item in that chain.

### 2. Step Design

Perform a lightweight dual design for the current step.

#### 2.1 Codex Local Design

Produce a compact JSON plan:

```json
{
  "approach": "implementation approach",
  "doneConditions": ["condition 1", "condition 2"],
  "risks": ["risk 1"],
  "needsSplit": false,
  "splitReason": null,
  "proposedSubsteps": null
}
```

Design requirement:
- While planning the step, explicitly account for where necessary comments must be added in the implementation

#### 2.2 Optional Designer Pass

If `designer != codex`, request an independent step design from that provider using a direct foreground `ask` call.

Recommended prompt:

```bash
CCB_CALLER=codex ask <designer> --foreground --timeout 300 <<'EOF'
请使用简体中文作答；如果必须返回 JSON，请保持 JSON 键名为英文，仅将自然语言内容写成中文。

Independent step design. Return JSON only.
The eventual implementation must include sufficient necessary comments for non-obvious logic, invariants, state transitions, edge cases, and maintenance-critical constraints.

Step: [title]
Task goal: [goal]
Context:
- [key file]
- [constraint]

Return:
{
  "approach": "string",
  "doneConditions": ["string"],
  "risks": ["string"],
  "needsSplit": true,
  "splitReason": "string or null",
  "proposedSubsteps": ["string"] or null
}
EOF
```

Hard constraint:
- Even when the external designer must return JSON only, keep this as wrapped `ask`
- Do NOT add `--no-wrap` unless this flow explicitly requires raw transport for that step

If the external response is unavailable or invalid, continue with Codex design only and record that downgrade.

#### 2.3 Merge

Codex merges the local and external designs:
- union `doneConditions` (dedupe, keep max 2)
- union `risks`
- resolve approach conflicts
- decide `needsSplit`

### 3. Split Check

If `needsSplit=false`, continue to execution.

If `needsSplit=true`:
- validate `proposedSubsteps`:
  - 3-7 items
  - atomic, ordered, non-overlapping
- update the current step with `substeps`
- set `current = { "type": "substep", "stepIndex": N, "subIndex": 1 }`
- regenerate `.ccb/todo.md`
- append a `step_split` entry to `.ccb/plan_log.md`
- trigger `bash ~/.codex/skills/tr/scripts/autoloop.sh once` if available
- output: `Split applied. Next: first substep. Use /tr (autoloop will trigger if running).`

Do not mark the parent step `done` when only a split was applied.

### 4. Execute

Based on the merged design, implement the step while keeping scope tight to the agreed `doneConditions`.

Executor routing:
- `executor=codex` → implement locally
- `executor=opencode` → delegate repo-changing work to OpenCode if mounted; otherwise stop with a clear blocked reason
- `executor=codex+opencode` → Codex handles analysis and may delegate large or repetitive repo-changing edits to OpenCode

Key rule: do not advance the step to `done` until Review passes.

Comment requirement:
- Add concise, necessary comments for non-obvious logic, state transitions, invariants, edge-case handling, and workaround code
- Prefer comments that explain **why** or important constraints, not comments that merely restate obvious code
- Keep public interfaces, complex helpers, and workflow glue understandable to a future maintainer without re-deriving intent from scratch
- If the touched code is already comment-free and straightforward, do not add noise; add comments where lack of explanation would slow down maintenance or review
- Treat missing necessary comments as unfinished work, not as an optional polish item

### 5. Review

You MUST load and execute the `review` skill in the same turn for this subphase.
Do not replace it with an ad-hoc local review.
Do not ask the user to manually run `/review` or `/tr`.

Run `review` in `step` mode using:
- `target`: current step title
- `doneConditions`: merged step conditions
- `changedFiles`: files changed during execution
- `proof`: concise execution summary, including important commands / outputs

The review result must produce a final verdict: `PASS`, `FIX`, or `BLOCKED`.

Hard constraint:
- `/review` MUST obtain a valid external review payload from every configured non-Codex reviewer in the reviewer chain
- If any reviewer resolves to `codex`, is unavailable, or returns invalid JSON, treat the step as `BLOCKED`
- Do not finalize the step on Codex-only review
- Missing necessary comments on non-obvious code should usually result in `FIX`, not `PASS`

### 6. Test (Optional but Usually Needed)

Codex decides whether testing is needed:
- code changes → usually yes
- docs / comments only → usually no
- refactors → regression coverage usually yes

Run the narrowest relevant validation first:
- targeted unit / integration tests
- specific build / lint commands related to changed files
- broader checks only if necessary

If tests fail:
- fix and re-run once if the cause is within current scope
- otherwise mark blocked or record a justified known issue

### 7. Finalize Current Step

If the final step verdict is `PASS`:

1. Mark the current step/substep `done`
2. Advance `current` to the next todo item
3. Set the new active item to `doing` if one exists
4. Regenerate `.ccb/todo.md`
5. Append a `step_completed` entry to `.ccb/plan_log.md` with:
   - step title
   - verification summary
   - changed files
6. Trigger `bash ~/.codex/skills/tr/scripts/autoloop.sh once` if available

Output:
- if more steps remain → `Step N complete. Next: [title]. Use /tr`
- if all steps are done → `Task complete!` and continue to Final Review

If the verdict is `FIX`:
- keep the current item active
- summarize max 3 fix items
- iterate once more within the same step when appropriate

If the verdict is `BLOCKED`:
- mark current item `blocked`
- regenerate `.ccb/todo.md`
- append a `step_blocked` log entry
- include the cross-review failure reason in the log entry when applicable
- stop

### 8. Final Review

Triggered when `current.type == "none"`.

You MUST load and execute the `review` skill in the same turn for this final gate.
Do not replace it with an ad-hoc local review.
Do not ask the user to manually run `/review` or `/tr`.

Run `review` in `task` mode using:
- `target`: `state.json.taskName`
- `doneConditions`: `state.json.finalDone`
- `changedFiles`: all files changed during the task
- `proof`: accumulated step summaries + validation notes

The same hard constraint applies here: no task completion without a valid external non-Codex review chain.

### 9. Issue Handling After Final Review

- **No issues** → continue to Summary Report
- **Minor issues** → fix directly, re-run focused validation, then re-run task review
- **Medium issues** (1-2 extra steps) → append 1-2 new steps to `state.json`, set `current` to the first appended step, regenerate todo/log, then continue with `/tr`
- **Large issues** (>2 steps) → record them in the final report and suggest a follow-up `/tp`
- **Unreasonable requirement** → document why and close with a clear note

### 10. Summary Report

Write `final/<task-name>-report.md` containing:
- Task Overview
- Implementation Summary
- Steps Executed
- Key Decisions
- Issues Encountered & Resolutions
- Final Verification Results
- Recommendations / follow-up items

Append a `task_reported` entry to `.ccb/plan_log.md`.

---

## Principles

1. **Shortest path**: execute directly; split only when needed
2. **State is canonical**: `.ccb/state.json` is the source of truth
3. **Review gates completion**: do not mark `done` before review passes
4. **Recoverable history**: every important transition updates `.ccb/plan_log.md`
