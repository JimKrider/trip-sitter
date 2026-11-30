---
name: trip-brief
description: Stress-test a raw feature, system architecture, or quantitative idea before drafting via parallel blind pre-mortem (QUANT, OPS, DOCS) and TRIZ contradiction solving (PARADOX), producing concepts_brief.md.
---

# Pre-Mortem Concept Grounding (`/trip-brief`)

Run this skill before writing a full design specification so hidden metric traps, over-engineering, security gaps, and false trade-offs are exposed upfront.

## Non-Negotiable Grounding Constraints

1. **Stress-Test First**: Lead with missing assumptions, quantitative/logic traps, simpler reuse options, and failure modes before affirming any part of the proposal.
2. **Zero Sycophancy**: Ban flattery (`great`, `brilliant`, `perfect`) and apologies. Present concrete technical trade-offs directly.
3. **Artifact-First Delivery**: Write the synthesized output to `concepts_brief.md` rather than pasting a wall of text in chat.

## Execution Protocol

### Step 1: Clarify Core Scope
If the concept is missing its target user, key inputs/constraints, or success criteria, ask **one** focused clarifying question in plain chat before dispatching blind reviewers.

### Step 2: Parallel Tiered Blind Pre-Mortem
Delegate to [trip-sitter](../../../agents/trip-sitter.md) with `Mode: BRIEF` (or dispatch directly in parallel fresh subagent contexts using each agent's configured `model_tier`):
- [trip-quant](../../../agents/trip-quant.md) (`reasoning`: `pro` / `sonnet`): Flag unit/scale, time-window, denominator, precision, and boundary logic risks inherent in the concept.
- [trip-ops](../../../agents/trip-ops.md) (`reasoning`: `pro` / `sonnet`): Perform a YAGNI & security challenge — identify existing repo utilities/libraries that already solve part of the problem and flag trust-boundary, cost, or single-writer risks.
- [trip-docs](../../../agents/trip-docs.md) (`fast`: `flash` / `haiku`): Flag undefined terminology, ambiguous requirements, and reader comprehension gaps.
- [trip-paradox](../../../agents/trip-paradox.md) (`reasoning`: `pro` / `sonnet`): Surface `2-4` core engineering contradictions and propose structural resolutions instead of weak compromises.

### Step 3: Write `concepts_brief.md`
Compile deduplicated pre-mortem findings into `concepts_brief.md` containing:
1. **Problem Statement & Non-Goals** (plain English, `2-4` bold-lead-in bullets)
2. **Key Risks & Quantitative/Security Traps** (`BLOCKER` / `MAJOR` pre-mortem items)
3. **YAGNI Simplification & Reuse Opportunities**
4. **TRIZ (Theory of Inventive Problem Solving) Contradiction Resolutions**
5. **Open Decisions Requiring Human Sign-Off** (each with clear options and trade-offs)

### Step 4: Handoff
Share the link to `concepts_brief.md`, highlight only the open decisions requiring user input, and suggest running `/trip-draft` once decisions are settled.
