<!-- TRIP-SITTER-SYNC
source_path: GEMINI.md
source_sha256: 7ad42e474c691103300a5a9f476cda3454cc6c5e7c40f160811cc87328d5ac4d
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/GEMINI.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/GEMINI.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [GEMINI.md](https://github.com/JimKrider/trip-sitter/blob/main/GEMINI.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/GEMINI.md) | **Source SHA-256**: `7ad42e474c691103` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Trip Sitter — Gemini CLI Context

Trip Sitter enforces **Two-Key Grounding** for specs, codebases, documentation, and quantitative models:

- **Key 1 (Deterministic Gate, AST Categorizer & Slicer)**: Resolve `scripts/grounding_check.py` from this Trip Sitter extension's installation directory (or `./scripts/grounding_check.py` inside `trip-sitter`) and run `python3 <extension-root>/scripts/grounding_check.py --audit-doc <target> --repo-root . --abort-on-key1-fail --plan-channels --emit-slices .tripsitter/slices --json` (plus `--recheck` on Pass 2+ via `--ledger-jsonl` / `TRIP_SITTER_RUNS_JSONL`, `--check-glossary`, `--max-sentence-words 85`, `--sibling-manifest`, or `--extract-nodes` for full JSON node trees) before any narrative review. Key 1 checks paths, links, stubs, YAML colons, dual-packed cells, glossary coverage, sentence lengths, sibling stale claims (`STALE_SIBLING_CLAIM`), `gcloud --args` duplicate flags (`DUPLICATE_GCLOUD_ARGS_FLAG`), Python `ast` lexical scopes (`UNBOUND_PYTHON_NAME`), and CLI flags/symbols (`0` LLM tokens, `SKIPPED_KEY1_FAIL` on failure), and prepends a `tree-sitter`-style pre-parsed category node queue onto each slice. Pass `--ignore-glob` or add `.tripsitterignore` to exclude untracked runtime state files.
- **Key 2 (Five Blind Tiered Channels)**: Dispatch only required read-only channels (`trip-docs` & `trip-sync` on fast `flash`/`haiku`; `trip-quant`, `trip-proof`, & `trip-ops` on reasoning `pro`/`sonnet`, coordinated by `trip-sitter` in `agents/`) against their pre-categorized `.tripsitter/slices/slice__<channel>.md` slices. Verify every pre-parsed node (with Python for numbers — zero mental math) plus negative-space omissions (missing locks, auth checks, or rollbacks). If a required channel fails in an isolated context, report it as `NOT_RUN` rather than 0 findings.

## Slash Commands & Progressive Skills

Use the bundled slash commands (`commands/*.toml`) or activate the corresponding skill under `skills/` on demand:

| Command | Skill File | Purpose |
| :--- | :--- | :--- |
| `/trip-check` | [skills/trip-check/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md) | Two-Key hallucination and grounding audit |
| `/trip-brief` | [skills/trip-brief/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-brief/SKILL.md) | Pre-mortem stress test and TRIZ (Theory of Inventive Problem Solving) contradiction-solving brief |
| `/trip-draft` | [skills/trip-draft/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-draft/SKILL.md) | Section-by-section grounded specification drafting |
| `/trip-resolve` | [skills/trip-resolve/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-resolve/SKILL.md) | Patch blockers and seal SHA-256 ledger blocks |
| `/trip-build` | [skills/trip-build/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-build/SKILL.md) | 0%-overlap Git worktree implementation execution |
| `/trip-drift` | [skills/trip-drift/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md) | Live code-vs-documentation reality drift scan |
| `/trip-map` | [skills/trip-map/SKILL.md](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-map/SKILL.md) | Contract-focused directory `README.md` mapping |

## Grounding, Telemetry & Contributor Rules

1. **Zero Emojis**: Emit uppercase ASCII status tokens only (`GO`, `NO-GO`, `GROUNDED -- TWO-KEY GO`, `DRIFTING -- REVISE`, `HALLUCINATING -- NO-GO`, `BLOCKER`, `MAJOR`, `NIT`, `NOT_RUN`, `SKIPPED_KEY1_FAIL`, `SKIPPED_ROUTER`, `SKIPPED_CLEAN_CACHE`, `IN_SYNC`, `OUT_OF_SYNC`).
2. **Standards on Demand**: Load universal standards from `resources/standards/` (`architecture-spec.md`, `quantitative-spec.md`, `implementation-plan.md`, `grounding-ledger.md`) and optional domain packs from `resources/standards/packs/` only when relevant to the target file.
3. **Optional Telemetry & Eval Streaming**: Telemetry is opt-in with zero hardcoded sheet or webhook IDs. Check `<extension-root>/scripts/telemetry_ledger.py --show-config`; when enabled, log runs with `--append-run` (or benchmark evals with `--append-eval`) using `--environment gemini-cli`. When unlinked, skip cleanly.
4. **Trip Sitter Contributors Only**: When editing canonical Markdown files (`GEMINI.md`, `docs/ARCHITECTURE.md`, `agents/*.md`, `skills/*/SKILL.md`, `resources/standards/**/*.md`) inside `JimKrider/trip-sitter`, regenerate and verify `.agents/skills/` and `gemini-sync/` with `python3 scripts/sync_gemini_bundle.py --build --verify`.
