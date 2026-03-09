---
name: tr
description: Execute current step in AutoFlow workflow. Use when running /tr or continuing task execution.
---

Execute the current AutoFlow step while Codex coordinates planning, implementation, review, and state updates.

Language rule:
- Unless the user explicitly requests another language, all visible replies, progress updates, summaries, and visible reasoning notes in `/tr` must use **简体中文**
- If a sub-step requires JSON-only output, keep JSON keys in English and use Chinese only in human-readable string values where allowed

Code quality rule:
- Any code produced during `/tr` must include **足够的必要注释**
- Comments should explain non-obvious intent, invariants, edge-case handling, workflow glue, and important constraints
- Lack of necessary comments means the step is not yet complete

For full instructions, see `references/flow.md`
For scripts, see `scripts/`
