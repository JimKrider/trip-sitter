<!-- TRIP-SITTER-SYNC
source_path: skills/trip-draft/SKILL.md
source_sha256: c42e37aa7b32245b68cbafaf3229d78af1da66f6c13ab0e0d6857bfdc9f66094
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-draft/SKILL.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-draft/SKILL.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [skills/trip-draft/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-draft/SKILL.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-draft/SKILL.md) | **Source SHA-256**: `c42e37aa7b32245b` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

---
name: trip-draft
description: Draft a grounded engineering, documentation, or quantitative specification section-by-section with human decision checkpoints and deterministic standards compliance, producing design_spec.md.
---

# Grounded Specification Drafting (`/trip-draft`)

Run this skill to turn an approved `concepts_brief.md` (or raw notes) into a crisp, verifiable specification (`design_spec.md`) built to pass both Key 1 deterministic checks and Key 2 blind review on the first run.

## Applicable Standards

Load the matching standard(s) from `../../resources/standards/` before drafting:
- Architecture & technical documentation: [architecture-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/architecture-spec.md)
- Quantitative, metric & benchmark models: [quantitative-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/quantitative-spec.md)
- Implementation & rollout plans: [implementation-plan.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/implementation-plan.md)
- Optional domain packs (when relevant): [packs/finance-crypto.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/packs/finance-crypto.md)

## Execution Protocol

### Step 1: Verify Ground Truth Before Writing
Before citing any file path, script, CLI flag, schema column, or existing pipeline in the draft, verify it directly against the repository on disk. Never invent placeholder paths or unverified formulas.

### Step 2: Enforce Deterministic Authoring Rules
Every section of `design_spec.md` must obey:
1. **Zero LLM Mental Math**: Every calculated metric, ratio, or benchmark specifies its exact deterministic script, query, or reproducible command and primary data source (`As_Of_Date` vintage).
2. **Zero Stubs**: Ban `TBD`, `TODO`, `FIXME`, and `PLACEHOLDER` tokens; if a decision is unresolved, pause and ask the human before continuing.
3. **Clean Tables & Concise Prose**: Avoid cramming multiple unrelated numbers into one slash-separated table cell, keep paragraphs concise (`<= 120` words) and sentences crisp (`--max-sentence-words`), define acronyms in a glossary table or on first use, and follow key tables with `2-4` scannable bold-lead-in takeaways.
4. **Explicit Ownership, Security, CLI Hygiene & Rollback**: Name the single writer for every persisted store, define trust/auth boundaries, use `--flag=val` (never repeated standalone `--flag` tokens) inside `gcloud ... --args`, and specify exact verification commands and rollback steps.

### Step 3: Section-by-Section Checkpoints
Draft `design_spec.md` iteratively in logical blocks (Overview & Non-Goals -> Data/Model Contracts & Provenance -> Architecture, Security & Ownership -> Verification & Rollback), pausing briefly after major trade-offs for user alignment.

### Step 4: Self-Run Key 1 + Local Tests & Handoff
1. Batch edits cleanly, then run `python3 <plugin-root>/scripts/grounding_check.py --audit-doc design_spec.md --repo-root <target-repo>` (`../../scripts/grounding_check.py` relative to this skill) plus local `pytest` / `unittest` to `0` errors before dispatching Key 2 `/trip-check`.
2. Hand back the file link and recommend running `/trip-check design_spec.md` to execute the blind 5-channel audit.
