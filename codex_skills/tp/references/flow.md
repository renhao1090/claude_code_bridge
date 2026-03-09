# AutoFlow Plan (Codex Version)

Create executable plan artifacts: `.ccb/todo.md` + `.ccb/state.json` + `.ccb/plan_log.md`

**File formats**: See `~/.codex/skills/docs/formats.md`
**Protocol**: See `~/.codex/skills/docs/protocol.md`

---

## Hard Gate

- `/tp` is a **two-phase** flow: first create a draft, then wait for explicit confirmation.
- Draft phase **MUST NOT** write `.ccb/*`, **MUST NOT** start `autoloop`, and **MUST NOT** trigger `/tr`.
- Only an explicit confirm command may persist the plan:
  - `/tp confirm`
  - `/tp confirm replace` (only when replacing an active task is truly intended)
- A user follow-up plain-text confirmation is also valid **only** when it is explicit and there is a pending `/tp` draft in cache:
  - equivalent to `/tp confirm`: `确认`, `确认计划`, `同意`, `按此计划写入`, `可以开始写入`
  - equivalent to `/tp confirm replace`: `确认替换`, `确认覆盖当前任务`, `同意替换当前计划`
- Revisions use `/tp adjust <changes>`.
- Store pending drafts outside the repo via `python3 ~/.codex/skills/tp/scripts/draft_store.py`.

---

## Execution Flow

### 1. Resolve Mode

Interpret `$ARGUMENTS` with these modes:

- `confirm` or `confirm ...` → **Confirm Path**
- `adjust` or `adjust ...` → **Adjust Draft Path**
- anything else → **New Draft Path**

If the user did **not** type `/tp ...` on this turn but there is a pending draft in cache, inspect the latest user message:
- if it is an explicit approval phrase from the list above, treat it exactly as **Confirm Path**
- if it is an explicit replacement approval phrase from the list above, treat it exactly as **Confirm Path** with replace intent
- otherwise do **not** assume confirmation from vague replies such as `ok`, `继续`, `好的`, `行`, `开始吧`

### 2. Active Task Guard

Before generating or applying a new plan, inspect `.ccb/state.json` if it exists.

If an active task already exists and `current.type != "none"`:
- summarize the active task briefly
- do **not** overwrite it silently
- ask the user to choose one of:
  - continue the active task with `/tr`
  - revise the pending draft with `/tp adjust ...`
  - explicitly replace it with `/tp confirm replace`

### 3. Draft / Adjust Path

#### 3.1 Gather Inputs

- For **new draft** mode, use the requirement from `$ARGUMENTS`.
- For **adjust** mode:
  1. Load the cached draft:
     ```bash
     python3 ~/.codex/skills/tp/scripts/draft_store.py load --repo-root .
     ```
  2. If no draft exists, stop and tell the user to run `/tp <requirement>` first.
  3. Merge the user's adjustment request with the loaded draft before re-running planning.

#### 3.2 Collaborative Design

Invoke:

```text
/all-plan
MODE: draft_only
CALLER: tp
REQUIREMENT:
<current requirement or adjusted requirement>
```

Extract from `/all-plan`:
- `goal`
- `nonGoals`
- ordered `steps`
- `finalDone`
- `resolvedRoles`
- `resolvedRoleChains`
- `roleRuntime`
- key risks / review notes
- enough repo context to rebuild the plan later (`taskName`, `context`, `constraints`)

Hard constraint:
- the `/all-plan` call above is **draft-only**
- it must return plan content only
- it must **not** write `plans/*`
- it must **not** write `.ccb/*`
- it must **not** modify implementation/source files

Before saving the draft, validate `resolvedRoleChains.reviewers`:
- it must contain at least one non-Codex provider
- every configured reviewer must be a non-Codex provider
- if any reviewer resolves to `codex`, `null`, `off`, or the chain is empty, stop and ask the user to fix `.autoflow/roles*.json` or the fallback role table

#### 3.3 Save Draft Only

Build a draft JSON object with at least:

```json
{
  "taskName": "<Task Name>",
  "requirement": "<latest requirement text>",
  "goal": "<goal>",
  "nonGoals": ["<non-goal>"],
  "steps": ["S1 title", "S2 title"],
  "finalDone": ["criterion 1", "criterion 2"],
  "resolvedRoles": {
    "designer": "<resolved designer>",
    "inspiration": "<primary inspiration or null>",
    "reviewer": "<primary reviewer, must be non-codex>",
    "executor": "<resolved executor>"
  },
  "resolvedRoleChains": {
    "inspirations": ["<provider>"],
    "reviewers": ["<provider>", "<provider>"]
  },
  "roleRuntime": {
    "inspirations": [
      { "provider": "<provider>", "status": "<used|disabled|skipped_unavailable|skipped_not_needed>" }
    ],
    "reviewers": [
      { "provider": "<provider>", "status": "<used|disabled|skipped_unavailable>" }
    ]
  },
  "objective": {
    "goal": "<goal>",
    "nonGoals": ["<non-goal>"],
    "doneWhen": "<one-line done summary>"
  },
  "context": {
    "repoType": "<type>",
    "keyFiles": ["<path>"],
    "background": "<why>"
  },
  "constraints": ["<constraint>"],
  "reviewNotes": ["<important review note>"]
}
```

Save it outside `.ccb/`:

```bash
cat <<'EOF' | python3 ~/.codex/skills/tp/scripts/draft_store.py save --repo-root .
<draft JSON>
EOF
```

#### 3.4 Show Summary And Stop

Display:

```markdown
## Plan Draft

**Goal**: [goal]
**Non-goals**: [nonGoals]

**Steps**:
1. [step 1]
2. [step 2]

**Acceptance**:
- [criterion 1]
- [criterion 2]

**Notes**:
- [important review note]
```

Then explicitly state:
- the draft is cached but **not yet applied**
- `.ccb/todo.md`, `.ccb/state.json`, `.ccb/plan_log.md` have **not** been written
- `/tr` will not start until the user explicitly confirms
- next actions:
  - `/tp confirm`
  - or reply directly with `确认`
  - if replacing an active task, use `/tp confirm replace` or reply `确认替换`
  - `/tp adjust <changes>`

Stop after that. Do not continue into file writes in the same turn unless `$ARGUMENTS` is already a confirm mode.

### 4. Confirm Path

#### 4.1 Load Draft

Load the cached draft:

```bash
python3 ~/.codex/skills/tp/scripts/draft_store.py load --repo-root .
```

If the draft is missing, stop and tell the user to run `/tp <requirement>` first.

#### 4.2 Re-check Active Task

If `.ccb/state.json` exists and `current.type != "none"`:
- only continue when the user explicitly used `confirm replace`
- otherwise stop and tell the user to continue with `/tr` or rerun `/tp confirm replace`

#### 4.3 Persist Confirmed Plan

After confirmation, create the canonical task files:

1. Create `.ccb/` if needed
2. Remove stale `.ccb/autoloop_state.json` if present
3. Write `.ccb/state.json`
4. Generate `.ccb/todo.md`
5. Write `.ccb/plan_log.md` with an initial `plan_created` entry

Required `state.json` content:

```json
{
  "taskName": "<Task Name>",
  "meta": {
    "roles": {
      "designer": "<resolved designer>",
      "inspiration": "<primary inspiration or null>",
      "reviewer": "<primary reviewer, must be non-codex>",
      "executor": "<resolved executor>"
    },
    "roleChains": {
      "inspirations": ["<provider>", "<provider>"],
      "reviewers": ["<provider>", "<provider>"]
    },
    "roleRuntime": {
      "inspirations": [
        { "provider": "<provider>", "status": "<used|disabled|skipped_unavailable|skipped_not_needed>" }
      ],
      "reviewers": [
        { "provider": "<provider>", "status": "<used|disabled|skipped_unavailable>" }
      ]
    },
    "planApproval": {
      "status": "confirmed",
      "approvedAt": "<ISO-8601 timestamp>",
      "source": "tp confirm"
    }
  },
  "objective": {
    "goal": "<goal>",
    "nonGoals": ["<non-goal>"],
    "doneWhen": "<one-line done summary>"
  },
  "context": {
    "repoType": "<type>",
    "keyFiles": ["<path>"],
    "background": "<why>"
  },
  "constraints": ["<constraint>"],
  "current": { "type": "step", "stepIndex": 1, "subIndex": null },
  "steps": [
    { "index": 1, "title": "S1 title", "status": "doing", "attempts": 0, "substeps": [] },
    { "index": 2, "title": "S2 title", "status": "todo", "attempts": 0, "substeps": [] }
  ],
  "finalDone": ["criterion 1", "criterion 2"]
}
```

### 5. Start Auto-Loop

Only after the confirmed plan is written:

```bash
bash ~/.codex/skills/tr/scripts/autoloop.sh start
```

If unavailable, continue and tell the user how to start it manually later.

### 6. Clear Draft Cache

After the confirmed files are written, clear the pending draft:

```bash
python3 ~/.codex/skills/tp/scripts/draft_store.py clear --repo-root .
```

### 7. Output

Display:

```text
Plan saved:
- .ccb/todo.md
- .ccb/state.json
- .ccb/plan_log.md

Next: Use /tr to start execution
```

---

## Principles

1. **Collaborative design first**: `/all-plan` owns planning quality
2. **Explicit approval gate**: no `.ccb/*` writes before `/tp confirm`
3. **Recoverable state**: `.ccb/*` becomes canonical only after confirmation
4. **Role snapshot**: freeze effective roles into `.ccb/state.json`
5. **No silent overwrite**: active work must be replaced explicitly
