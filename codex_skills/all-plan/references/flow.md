# All Plan (Codex Version)

Planning skill using abstract roles resolved from runtime role files first, then the fallback role table.

**Usage**: For complex features or architectural decisions requiring thorough planning.

**Roles used by this skill** (resolve in this order: `.autoflow/roles.session.json` → `.autoflow/roles.json` → fallback role table):
- `designer` — Primary planner, owns the plan from start to finish
- `inspiration` — Creative brainstorming consultants (`inspirations`, fallback `inspiration`; unreliable, use with judgment)
- `reviewer` — Scored quality gate reviewers (`reviewers`, fallback `reviewer`; every configured reviewer must pass)

---

## Input Parameters

From `$ARGUMENTS`:
- `requirement`: User's initial requirement or feature request
- `context`: Optional project context or constraints
- optional control headers for embedded mode:
  - `MODE: draft_only`
  - `CALLER: tp`

Mode rules:
- Default mode is `standalone`
- If `$ARGUMENTS` contains `MODE: draft_only`, switch to `draft_only`
- `draft_only` means:
  - return the full planning result to the caller
  - **MUST NOT** write `plans/*`
  - **MUST NOT** write `.ccb/*`
  - **MUST NOT** edit implementation/source files
  - **MUST NOT** start execution or suggest that implementation has already begun
- In any mode, `all-plan` is a planning skill only; it must never edit business code

---

## Execution Flow

### Phase 1: Requirement Clarification

**1.1 Structured Clarification (Option-Based)**

Use the **5-Dimension Planning Readiness Model** to ensure comprehensive requirement capture.

#### Readiness Dimensions (100 pts total)

| Dimension | Weight | Focus | Priority |
|-----------|--------|-------|----------|
| Problem Clarity | 30pts | What problem? Why solve it? | 1 |
| Functional Scope | 25pts | What does it DO? Key features | 2 |
| Success Criteria | 20pts | How to verify done? | 3 |
| Constraints | 15pts | Time, resources, compatibility | 4 |
| Priority/MVP | 10pts | What first? Phased delivery? | 5 |

#### Clarification Flow

```
ROUND 1:
  1. Parse initial requirement
  2. Identify 2 lowest-confidence dimensions (use Priority order for ties)
  3. Present 2 questions with options (1 per dimension)
  4. User selects options
  5. Update dimension scores based on answers
  6. Display Scorecard to user

IF readiness_score >= 80: Skip Round 2, proceed to 1.2
ELSE:
  ROUND 2:
    1. Re-identify 2 lowest-scoring dimensions
    2. Ask 2 more questions
    3. Update scores
    4. Proceed regardless (with gap summary)

QUICK-START OVERRIDE:
  - User can select "Proceed anyway" at any point
  - All dimensions marked as "assumption" in summary
```

#### Option Bank Reference

**Problem Clarity (30pts)**
```
Question: "What type of problem are you solving?"
Options:
  A. "Specific bug or defect with clear reproduction" → 27pts
  B. "New feature with defined business value" → 27pts
  C. "Performance/optimization improvement" → 24pts
  D. "General improvement or refactoring" → 18pts
  E. "Not sure yet - need exploration" → 9pts (flag)
  F. "Other: ___" → 12pts (flag)
```

**Functional Scope (25pts)**
```
Question: "What is the scope of functionality?"
Options:
  A. "Single focused component/module" → 23pts
  B. "Multiple related components" → 20pts
  C. "Cross-cutting system change" → 18pts
  D. "Unclear - need codebase analysis" → 10pts (flag)
  E. "Other: ___" → 10pts (flag)
```

**Success Criteria (20pts)**
```
Question: "How will you verify success?"
Options:
  A. "Automated tests (unit/integration/e2e)" → 18pts
  B. "Performance benchmarks with targets" → 18pts
  C. "Manual testing with checklist" → 14pts
  D. "User feedback/acceptance" → 12pts
  E. "Not defined yet" → 6pts (flag)
  F. "Other: ___" → 8pts (flag)
```

**Constraints (15pts)**
```
Question: "What are the primary constraints?"
Options:
  A. "Time-sensitive (deadline driven)" → 14pts
  B. "Must maintain backward compatibility" → 14pts
  C. "Resource/budget limited" → 12pts
  D. "Security/compliance critical" → 14pts
  E. "No specific constraints" → 10pts
  F. "Other: ___" → 8pts (flag)
```

**Priority/MVP (10pts)**
```
Question: "What is the delivery approach?"
Options:
  A. "MVP first, iterate later" → 9pts
  B. "Full feature, single release" → 9pts
  C. "Phased rollout planned" → 9pts
  D. "Exploratory - scope TBD" → 5pts (flag)
  E. "Other: ___" → 5pts (flag)
```

#### Gap Classification Rules

| Dimension Score | Classification | Handling |
|-----------------|----------------|----------|
| ≥70% of weight | ✓ Defined | Include in Design Brief |
| 50-69% of weight | ⚠️ Assumption | Carry forward as risk |
| <50% of weight | 🚫 Gap | Flag in brief, may need validation |

Example thresholds:
- Problem Clarity: ≥21 Defined, 15-20 Assumption, <15 Gap
- Functional Scope: ≥18 Defined, 13-17 Assumption, <13 Gap
- Success Criteria: ≥14 Defined, 10-13 Assumption, <10 Gap
- Constraints: ≥11 Defined, 8-10 Assumption, <8 Gap
- Priority/MVP: ≥7 Defined, 5-6 Assumption, <5 Gap

#### Clarification Summary Output

After clarification, generate:

```
CLARIFICATION SUMMARY
=====================
Readiness Score: [X]/100

Dimensions:
- Problem Clarity: [X]/30 [✓/⚠️/🚫]
- Functional Scope: [X]/25 [✓/⚠️/🚫]
- Success Criteria: [X]/20 [✓/⚠️/🚫]
- Constraints: [X]/15 [✓/⚠️/🚫]
- Priority/MVP: [X]/10 [✓/⚠️/🚫]

Assumptions & Gaps:
- [Dimension]: [assumption or gap description]

Proceeding to project analysis...
```

Save as `clarification_summary`.

**1.2 Analyze Project Context**

Use available tools to understand:
- Existing codebase structure (Glob, Grep, Read)
- Current architecture patterns
- Dependencies and tech stack
- Related existing implementations

If the current directory has little or no meaningful project context (for example: almost no source files, no recognizable stack, or obviously unrelated files), do NOT silently assume a generic solution.
Instead:
1. State clearly that the current directory lacks usable project context
2. Ask the user whether to continue with a generic plan or switch to the target project directory
3. Only proceed with a generic plan if the user explicitly confirms

**1.3 Research (if needed)**

If the requirement involves:
- New technologies or frameworks
- Industry best practices
- Performance benchmarks
- Security considerations

Use WebSearch to gather relevant information.

**1.4 Formulate Design Brief**

Create a comprehensive design brief incorporating clarification results:

```
DESIGN BRIEF
============
Readiness Score: [X]/100

Problem: [clear problem statement]
Context: [project context, tech stack, constraints]

Requirements:
- [requirement 1]
- [requirement 2]

Success Criteria:
- [criterion 1]
- [criterion 2]

Assumptions (from clarification):
- [assumption 1]

Gaps to Validate:
- [gap 1]

Research Findings: [if applicable]
```

Save as `design_brief`.

---

### Phase 2: Inspiration Brainstorming Chain

Send the design brief to the resolved inspiration chain for creative input. The inspiration providers excel at divergent thinking, aesthetic ideas, and unconventional approaches — but they are often unreliable, so treat all output as **reference only**.

Resolve inspirations with this priority:

1. `.autoflow/roles.session.json` → `roleChains.inspirations`, fallback `inspiration`
2. `.autoflow/roles.json` → `roleChains.inspirations`, fallback `inspiration`
3. Fallback role table → wrap `inspiration` as a one-item chain

Deduplicate providers while preserving order.

**2.1 Request Inspiration Sequentially**

For each provider in the resolved inspiration chain:

- Run a direct foreground shell call (NOT the `/ask` skill; `/ask` is async and would end the turn)
- If the resolved provider is the current host, generate this phase locally instead of recursively calling yourself
- If one provider is unavailable, record it as skipped and continue with the remaining inspiration providers
- If the full chain is empty / disabled / unavailable, skip Phase 2 entirely and proceed to Phase 3

Recommended prompt:

```bash
CCB_CALLER=codex ask <inspiration-provider> --foreground --timeout 300 <<'EOF'
请使用简体中文作答。

You are a creative brainstorming partner. Based on this design brief, provide INSPIRATION and CREATIVE IDEAS — not a full implementation plan.

DESIGN BRIEF:
[design_brief]

Provide:
1) 3-5 creative approaches or angles others might miss
2) Naming suggestions (for features, APIs, components) if applicable
3) UX/UI ideas or visual design inspiration if applicable
4) Unconventional solutions worth considering
5) Analogies from other domains that could inform the design

Be bold and creative. Practical feasibility is secondary — inspiration is the goal.
EOF
```

Capture each provider's stdout and save it into `inspiration_responses[]`.

**2.2 The `designer` Filters Inspiration Ideas**

After receiving all inspiration responses, the `designer` MUST:

1. Read all suggestions critically
2. Classify each idea:
   - **Adopt** — genuinely improves the design, feasible within constraints
   - **Adapt** — interesting kernel but needs reworking to be practical
   - **Discard** — creative but impractical, off-target, or contradicts requirements
3. Preserve provider attribution for each adopted / adapted / discarded item
4. Present the filtered list to the user:

```
INSPIRATION FILTER
==========================
Adopted:
- [provider] [idea]: [why it's valuable]

Adapted:
- [provider] [idea] → [how the `designer` will modify it]: [rationale]

Discarded:
- [provider] [idea]: [why it doesn't fit]
```

5. Ask user: "Do you agree with this selection, or want to override any decisions?"

Save filtered result as `adopted_inspiration`.

---

### Phase 3: The `designer` Creates the Plan

The `designer` is the sole planner. Use the design brief, project context, research findings, and adopted inspiration to create a complete implementation plan.

If the resolved `designer` is not Codex, stop here and tell the user to switch to the resolved `designer` pane and re-run `/all-plan`. Do NOT silently draft the plan locally as a substitute for another `designer`.

**3.1 Draft the Plan**

```
IMPLEMENTATION PLAN (Draft v1)
==============================
Goal: [1-sentence goal]

Architecture:
- Approach: [chosen approach with rationale]
- Key Components: [list]
- Data Flow: [if applicable]

Implementation Steps:
1. [Step title]
   - Actions: [specific actions]
   - Deliverables: [what will be produced]
   - Dependencies: [what's needed first]
2. [Step title]
   ...

Technical Considerations:
- [consideration 1]
- [consideration 2]

Risks & Mitigations:
| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| [risk] | H/M/L | H/M/L | [strategy] |

Acceptance Criteria:
- [ ] [criterion 1]
- [ ] [criterion 2]

Inspiration Credits (from `inspirations`):
- [provider] [adopted idea and how it was integrated]
```

Save as `plan_draft_v1`.

---

### Phase 4: Scored Review

Submit the plan to the resolved reviewer chain for scored review using the inline Rubric A below.

Resolve reviewers with this priority:

1. `.autoflow/roles.session.json` → `roleChains.reviewers`, fallback `reviewer`
2. `.autoflow/roles.json` → `roleChains.reviewers`, fallback `reviewer`
3. Fallback role table → wrap `reviewer` as a one-item chain

Hard constraints:

- Every configured reviewer must be non-Codex and available
- Do not silently shorten the reviewer chain
- If any reviewer is disabled / invalid / unavailable, stop and ask the user to fix the reviewer configuration

Reviewer stance:

- Assume the previous planner is a **junior contributor with a high mistake rate**
- Review skeptically and verify each claimed strength or mitigation instead of trusting the draft
- Actively search for missing requirements, hidden risks, shallow feasibility claims, and weak rationale
- If confidence is incomplete, score conservatively and prefer failing the round over passing a weak plan

**4.1 Submit Plan for Review**

Run a direct foreground shell call to each reviewer in order (NOT the `/ask` skill; `/ask` is async and would end the turn). If the resolved reviewer provider is the current host, perform the review locally instead of recursively calling yourself:

```bash
CCB_CALLER=codex ask <reviewer-provider> --foreground --timeout 300 <<'EOF'
[PLAN REVIEW REQUEST]
请使用简体中文作答；如果必须返回 JSON，请保持 JSON 键名为英文，仅将自然语言内容写成中文。

Review the following implementation plan using Rubric A. Score EACH dimension individually with detailed feedback.
Assume the previous planner is a junior contributor with a high mistake rate.
Review skeptically. Do not trust apparent completeness unless the plan itself proves it.
Actively look for omitted requirements, hidden risks, unrealistic steps, weak assumptions, and unclear ownership.
If uncertain, score conservatively and fail the review rather than passing a weak plan.
Rubric A dimensions and weights:
- clarity: 20%
- completeness: 25%
- feasibility: 25%
- risk_assessment: 15%
- requirement_alignment: 15%

Return your response as JSON with this exact structure:
{
  "review_type": "plan",
  "dimensions": {
    "clarity": {
      "score": N,
      "strengths": ["..."],
      "weaknesses": ["..."],
      "fix": "specific action to improve"
    },
    "completeness": {
      "score": N,
      "strengths": ["..."],
      "weaknesses": ["..."],
      "fix": "specific action to improve"
    },
    "feasibility": {
      "score": N,
      "strengths": ["..."],
      "weaknesses": ["..."],
      "fix": "specific action to improve"
    },
    "risk_assessment": {
      "score": N,
      "strengths": ["..."],
      "weaknesses": ["..."],
      "fix": "specific action to improve"
    },
    "requirement_alignment": {
      "score": N,
      "strengths": ["..."],
      "weaknesses": ["..."],
      "fix": "specific action to improve"
    }
  },
  "overall": N.N,
  "critical_issues": ["..."],
  "summary": "one-paragraph overall assessment"
}

--- PLAN START ---
[plan_draft_v1]
--- PLAN END ---
EOF
```

Capture each valid reviewer response into `review_round.reviews[]`.

**4.2 Parse and Judge**

After receiving all reviewer JSON responses:

```
iteration = 1

CHECK:
  - If EVERY reviewer has overall >= 7.0 AND no single dimension score <= 3 → PASS
  - Otherwise → FAIL
```

**4.3 Auto-Correction Loop (on FAIL)**

```
WHILE result == FAIL AND iteration <= 3:
  1. Read each reviewer's dimension weaknesses and fix suggestions
  2. Merge all reviewers' critical_issues lists
  3. Revise plan_draft to address ALL issues across the reviewer chain
  4. Save as plan_draft_v{iteration+1}
  5. Re-submit to EVERY reviewer in order (same template)
  6. iteration += 1
  7. Re-check PASS/FAIL

IF iteration > 3 AND still FAIL:
  Present all review rounds to user
  Ask: "Review did not pass after 3 rounds. How would you like to proceed?"
```

**4.4 Display Score Summary (on PASS)**

```
REVIEW: PASSED (Round [N])
=================================
| Reviewer | Overall | Min Dimension | Status |
|----------|---------|---------------|--------|
| [gemini] | X.XX/10 | X/10          | PASS   |
| [claude] | X.XX/10 | X/10          | PASS   |

Key Strengths:
- [merged from reviewer chain]

Addressed Issues:
- [issues fixed during iteration, if any]
```

---

### Phase 5: Final Output

Decide output behavior by mode:

- `standalone` → may save a plan document under `plans/`
- `draft_only` → must not write repo files; return the plan payload only

**5.1 Save Plan Document (standalone only)**

Write the final plan to a markdown file:

**File path**: `plans/{feature-name}-plan.md`

Use this template:

```markdown
# {Feature Name} - Solution Design

> Generated by all-plan (`designer` + `inspirations` + `reviewers`)

## Overview

**Goal**: [Clear, concise goal statement]

**Readiness Score**: [X]/100

**Reviewer Chain**: [N] reviewers passed in round [N]

**Generated**: [Date]
```

The plan document should also include these sections (continue the markdown template):

```markdown
## Requirements Summary

### Problem Statement
[Clear problem description]

### Scope
[What's in scope and out of scope]

### Success Criteria
- [ ] [criterion 1]
- [ ] [criterion 2]

### Constraints
- [constraint 1]

### Assumptions
- [assumption from clarification]
```

Continue the plan document with:

```markdown
## Architecture

### Approach
[Chosen architecture approach with rationale]

### Key Components
- **[Component 1]**: [description]
- **[Component 2]**: [description]

### Data Flow
[If applicable, describe data flow]
```

Continue with implementation and risk sections:

```markdown
## Implementation Plan

### Step 1: [Title]
- **Actions**: [specific actions]
- **Deliverables**: [what will be produced]
- **Dependencies**: [what's needed first]

### Step 2: [Title]
- **Actions**: [specific actions]
- **Deliverables**: [what will be produced]
- **Dependencies**: [what's needed first]

[Continue for all steps...]

---

## Technical Considerations

- [consideration 1]
- [consideration 2]

---

## Risk Management

| Risk | Impact | Likelihood | Mitigation |
|------|--------|------------|------------|
| [risk 1] | High/Med/Low | High/Med/Low | [strategy] |
| [risk 2] | High/Med/Low | High/Med/Low | [strategy] |

---

## Acceptance Criteria

- [ ] [criterion 1]
- [ ] [criterion 2]
- [ ] [criterion 3]
```

Finish the plan document with credits and appendix:

```markdown
---

## Inspiration Credits

| Idea | Status | How Integrated |
|------|--------|----------------|
| [provider] [idea 1] | Adopted | [how it was used] |
| [provider] [idea 2] | Adapted | [how it was modified] |

---

## Review Summary

| Reviewer | Overall | Key Concern |
|----------|---------|-------------|
| [gemini] | X.XX/10 | [main feedback] |
| [claude] | X.XX/10 | [main feedback] |

Review rounds: [N]

---

## Appendix

### Clarification Summary
[Include the clarification summary from Phase 1.1]

### Discarded Inspiration Ideas
[Ideas considered but not adopted, with rationale]

### Alternative Approaches Considered
[Brief notes on approaches evaluated but not chosen]
```

**5.2 Output to User**

If `standalone`, after saving the file, display to user:

```
PLAN COMPLETE
=============

✓ Plan saved to: plans/{feature-name}-plan.md

Summary:
- Goal: [1-sentence goal]
- Steps: [N] implementation steps
- Risks: [N] identified with mitigations
- Readiness: [X]/100
- Reviewer Chain: [N] reviewers passed in round [N]
- Inspiration Ideas: [N] adopted, [N] adapted, [N] discarded across [N] inspiration providers

Next: Review the plan and proceed with implementation when ready.
```

If `draft_only`, display instead:

```text
PLAN DRAFT COMPLETE
===================

✓ Draft plan prepared for `/tp`

Summary:
- Goal: [1-sentence goal]
- Steps: [N] implementation steps
- Risks: [N] identified with mitigations
- Readiness: [X]/100
- Reviewer Chain: [N] reviewers passed in round [N]
- Inspiration Ideas: [N] adopted, [N] adapted, [N] discarded across [N] inspiration providers

Important:
- No repo files were written
- No `plans/*` file was created
- No `.ccb/*` file was created
- No implementation/source code was modified

Next: return this plan to `/tp` and wait for explicit confirmation before any write.
```

---

## Principles

1. **`designer` Owns the Design**: The `designer` is the sole planner; inspirations and reviewers are consultants
2. **Structured Clarification**: Use option-based questions to systematically capture requirements
3. **Readiness Scoring**: Quantify requirement completeness before proceeding
4. **`inspiration` for Ideas Only**: Leverage creativity but never blindly follow any inspiration provider
5. **User Controls Inspiration**: User decides which ideas to adopt/discard
6. **`reviewer` as Quality Gate**: Every configured reviewer must pass Rubric A (>= 7.0) before proceeding
7. **Dimension-Level Feedback**: Each reviewer scores every dimension individually with actionable fixes
8. **Auto-Correction with Limits**: Max 3 review rounds; escalate to user if any reviewer still fails
9. **Concrete Deliverables**: Output actionable plan document, not just discussion notes
10. **Research When Needed**: Use WebSearch for external knowledge when applicable
11. **No Implementation Side Effects**: `draft_only` mode must be zero-write; even standalone mode may write only the plan document under `plans/`

---

## Notes

- This skill is designed for complex features or architectural decisions
- For simple tasks, use direct implementation instead
- Resolve `inspirations` / `reviewers` via runtime role files first. If no runtime override exists, use the fallback role table.
- Do NOT use the `/ask` skill for Phase 2 or Phase 4; use direct foreground `ask --foreground` so the same turn can continue after the reply arrives.
- If some inspiration providers are unavailable, continue with the remaining inspiration providers; if none remain, skip Phase 2 and proceed directly to Phase 3
- If any configured reviewer is disabled (`null` / `off`) or unavailable, stop and ask the user to fix the reviewer chain before proceeding
- Standalone plans are saved to `plans/` directory with descriptive filenames
- When invoked from `/tp`, always use `MODE: draft_only` and do not write any repo files
