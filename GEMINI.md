# Trip Sitter — Gemini CLI Context

Trip Sitter enforces **Two-Key Grounding** for specs, codebases, documentation, and quantitative models:

- **Key 1 (Deterministic Gate)**: Resolve `scripts/grounding_check.py` from this Trip Sitter extension's installation directory (or `./scripts/grounding_check.py` when working inside the `trip-sitter` repo itself) and run `python3 <extension-root>/scripts/grounding_check.py --audit-doc <target> --repo-root . --json` before any narrative review. Pass `--ignore-glob` or add a repo-root `.tripsitterignore` to exclude untracked runtime state files.
- **Key 2 (Five Blind Channels)**: Keep audit lenses orthogonal and read-only (`trip-quant`, `trip-proof`, `trip-docs`, `trip-ops`, `trip-sync`, coordinated by `trip-sitter` in `agents/`). Never perform mental math; verify numbers with Python or exact source quotes. If a channel cannot run in an isolated context, report it as `NOT_RUN` rather than 0 findings.

## Slash Commands & Progressive Skills

Use the bundled slash commands (`commands/*.toml`) or activate the corresponding skill under `skills/` on demand:

| Command | Skill File | Purpose |
| :--- | :--- | :--- |
| `/trip-check` | [skills/trip-check/SKILL.md](skills/trip-check/SKILL.md) | Two-Key hallucination and grounding audit |
| `/trip-brief` | [skills/trip-brief/SKILL.md](skills/trip-brief/SKILL.md) | Pre-mortem stress test and TRIZ (Theory of Inventive Problem Solving) contradiction-solving brief |
| `/trip-draft` | [skills/trip-draft/SKILL.md](skills/trip-draft/SKILL.md) | Section-by-section grounded specification drafting |
| `/trip-resolve` | [skills/trip-resolve/SKILL.md](skills/trip-resolve/SKILL.md) | Patch blockers and seal SHA-256 ledger blocks |
| `/trip-build` | [skills/trip-build/SKILL.md](skills/trip-build/SKILL.md) | 0%-overlap Git worktree implementation execution |
| `/trip-drift` | [skills/trip-drift/SKILL.md](skills/trip-drift/SKILL.md) | Live code-vs-documentation reality drift scan |
| `/trip-map` | [skills/trip-map/SKILL.md](skills/trip-map/SKILL.md) | Contract-focused directory `README.md` mapping |

## Grounding, Telemetry & Contributor Rules

1. **Zero Emojis**: Emit uppercase ASCII status tokens only (`GO`, `NO-GO`, `GROUNDED -- TWO-KEY GO`, `DRIFTING -- REVISE`, `HALLUCINATING -- NO-GO`, `BLOCKER`, `MAJOR`, `NIT`, `NOT_RUN`, `IN_SYNC`, `OUT_OF_SYNC`).
2. **Standards on Demand**: Load universal standards from `resources/standards/` (`architecture-spec.md`, `quantitative-spec.md`, `implementation-plan.md`, `grounding-ledger.md`) and optional domain packs from `resources/standards/packs/` only when relevant to the target file.
3. **Optional Telemetry & Eval Streaming**: Telemetry is opt-in with zero hardcoded sheet or webhook IDs. Check `<extension-root>/scripts/telemetry_ledger.py --show-config`; when enabled, log runs with `--append-run` (or benchmark evals with `--append-eval`) using `--environment gemini-cli`. When unlinked, skip cleanly.
4. **Trip Sitter Contributors Only**: When editing canonical Markdown files (`GEMINI.md`, `docs/ARCHITECTURE.md`, `agents/*.md`, `skills/*/SKILL.md`, `resources/standards/**/*.md`) inside `JimKrider/trip-sitter`, regenerate and verify `.agents/skills/` and `gemini-sync/` with `python3 scripts/sync_gemini_bundle.py --build --verify`.
