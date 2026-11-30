<!-- TRIP-SITTER-SYNC
source_path: GEMINI.md
source_sha256: 137f5807535f6dac4d6ccefaf478f242b47805da97b2248d05419fe76161d053
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/GEMINI.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/GEMINI.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [GEMINI.md](https://github.com/JimKrider/trip-sitter/blob/main/GEMINI.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/GEMINI.md) | **Source SHA-256**: `137f5807535f6dac` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Trip Sitter — Gemini CLI Context

Trip Sitter enforces **Two-Key Grounding** for specs, codebases, documentation, and quantitative models:

- **Key 1 (Deterministic Gate)**: Run `python3 scripts/grounding_check.py --audit-doc <target> --json` (or `--strict` for repo/plugin checks) before any narrative review. Never substitute LLM intuition for deterministic path, link, stub, budget, or hash checks.
- **Key 2 (Five Blind Channels)**: Keep audit lenses orthogonal and read-only (`trip-quant`, `trip-proof`, `trip-docs`, `trip-ops`, `trip-sync`, coordinated by `trip-sitter` in `agents/`). Never perform mental math; verify numbers with Python or exact source quotes. If a channel cannot run in an isolated context, report it as `NOT_RUN` rather than 0 findings.

## Slash Commands & Progressive Skills

Use the bundled slash commands (`commands/*.toml`) or load the corresponding skill under `skills/` on demand:

| Command | Skill File | Purpose |
| :--- | :--- | :--- |
| `/trip-check` | [skills/trip-check/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md) | Two-Key hallucination and grounding audit |
| `/trip-brief` | [skills/trip-brief/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-brief/SKILL.md) | Pre-mortem stress test and TRIZ contradiction solving |
| `/trip-draft` | [skills/trip-draft/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-draft/SKILL.md) | Section-by-section grounded specification drafting |
| `/trip-resolve` | [skills/trip-resolve/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-resolve/SKILL.md) | Patch blockers and seal SHA-256 ledger blocks |
| `/trip-build` | [skills/trip-build/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-build/SKILL.md) | 0%-overlap Git worktree implementation execution |
| `/trip-drift` | [skills/trip-drift/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md) | Live code-vs-documentation reality drift scan |
| `/trip-map` | [skills/trip-map/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-map/SKILL.md) | Contract-focused directory `README.md` mapping |

## Grounding & Sync Rules

1. **Zero Emojis**: Emit uppercase ASCII status tokens only (`GROUNDED`, `DRIFTING`, `HALLUCINATING`, `BLOCKER`, `MAJOR`, `NIT`, `NOT_RUN`, `IN_SYNC`, `OUT_OF_SYNC`).
2. **Standards on Demand**: Load universal standards from `resources/standards/` (`architecture-spec.md`, `quantitative-spec.md`, `implementation-plan.md`, `grounding-ledger.md`) and optional domain packs from `resources/standards/packs/` only when relevant to the target file.
3. **Sync Verification**: After editing any Trip Sitter Markdown asset in this repository, run `python3 scripts/sync_gemini_bundle.py --build` and verify zero drift with `python3 scripts/sync_gemini_bundle.py --verify`.
