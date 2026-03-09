---
name: all-plan
description: Collaborative planning using abstract roles (designer + inspiration + reviewer), with support for draft-only planning when invoked from tp.
metadata:
  short-description: designer plans + inspiration brainstorms + reviewer scores
---

# All Plan (Claude Version)

Collaborative planning using abstract roles resolved from runtime role files first, then the fallback role table.

Highlights:
- 5-Dimension requirement clarification (retained)
- `inspiration` brainstorming for creative/aesthetic ideas
- `designer` creates the full plan independently
- `reviewer` scores the plan using Rubric A (must pass >= 7.0)
- Auto-correction loop (max 3 rounds)

Execution notes:
- Run this skill from the pane of the resolved `designer`
- For `inspiration` and `reviewer`, use direct foreground shell calls (`ask --foreground`), not the `/ask` skill
- If the resolved `designer` is not the current host, stop and tell the user to run `/all-plan` from that provider pane
- If invoked by `/tp`, honor draft-only mode: return the plan content but do not write any repo files

For full instructions, see `references/flow.md`
