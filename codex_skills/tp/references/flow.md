# AutoFlow Plan (Codex Version)

Create executable plan artifacts: `.ccb/todo.md` + `.ccb/state.json` + `.ccb/plan_log.md`

**File formats**: See `~/.codex/skills/docs/formats.md`
**Protocol**: See `~/.codex/skills/docs/protocol.md`

---

## Architecture Note

- Codex owns both planning coordination and file creation in this version.
- Use `/all-plan` for the collaborative design pass.
- Persist the approved task as canonical mid-term memory under `.ccb/`.

---

## Execution Flow

### 1. Initialize

- Get requirement from `$ARGUMENTS`
- Analyze the project: stack, key files, adjacent patterns, constraints
- If the requirement depends on unfamiliar libraries / APIs / current best practices, research official docs before finalizing the plan

If `.ccb/state.json` already exists and `current.type != "none"`, do not silently overwrite it:
- summarize the active task
- ask the user whether to replace it with a new `/tp` plan or continue with `/tr`

### 2. Collaborative Design

Invoke `/all-plan <requirement>`.

Extract from the `/all-plan` result:
- `goal`
- `nonGoals`
- ordered `steps`
- `finalDone` (acceptance criteria)
- `resolvedRoles`
- `resolvedRoleChains`
- `roleRuntime`
- key risks / review notes

Before moving on, validate `resolvedRoleChains.reviewers`:
- it must contain at least one non-Codex provider
- every configured reviewer must be a non-Codex provider
- if any reviewer resolves to `codex`, `null`, `off`, or the chain is empty, stop and ask the user to configure `.autoflow/roles*.json` or the fallback role table so `/tr` can perform mandatory cross-review

### 3. User Confirmation

Show a concise summary:

```markdown
## Plan Summary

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

Ask for explicit confirmation before writing `.ccb/*`.

Make the confirmation note explicit:
- `/tr` will block if any configured reviewer in the reviewer chain cannot perform external cross-review

### 4. Save Files

After confirmation:

1. Create `.ccb/` if needed
2. Write `.ccb/state.json` using the canonical format
3. Generate `.ccb/todo.md` from the same state
4. Write `.ccb/plan_log.md` with an initial `plan_created` entry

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
    }
  },
  "objective": {
    "goal": "<goal>",
    "nonGoals": "<non-goals>",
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

Try to start the Codex auto-loop helper:

```bash
bash ~/.codex/skills/tr/scripts/autoloop.sh start
```

If that script is unavailable or the environment lacks `bash` / `python3`, continue without auto-loop and tell the user how to start it manually later.

### 6. Output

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

1. **Collaborative design first**: `/all-plan` owns the planning quality gate
2. **Recoverable state**: `.ccb/*` is the canonical task memory after planning
3. **Role snapshot**: freeze effective roles into `.ccb/state.json`
4. **No silent overwrite**: respect an active task unless the user confirms replacement
