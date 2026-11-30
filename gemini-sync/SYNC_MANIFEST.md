# Trip Sitter Gemini Sync Manifest

- **Repository**: [JimKrider/trip-sitter](https://github.com/JimKrider/trip-sitter) (branch `main`)
- **Bundle Tree SHA-256**: `b20c3ed6be963e46e25dbf03913c1751f31e202ebe7d631109d4a4a1b963539f` (short: `b20c3ed6be963e46`)
- **Synced Canonical Sources**: `22` (`25` total files in `gemini-sync/`)
- **Live Remote Manifest (JSON)**: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/gemini-sync/sync_manifest.json

## How to Tell If Your Copy Is Out of Sync

1. **Inside Gemini Web / Gems / NotebookLM**: Ask Gemini for the `Bundle Tree SHA-256` in its attached `SYNC_MANIFEST.md` and compare it against the live `bundle_tree_sha256` at https://raw.githubusercontent.com/JimKrider/trip-sitter/main/gemini-sync/sync_manifest.json. If the hashes differ, re-download `gemini-sync/` (or the latest GitHub Actions `trip-sitter-gemini-sync` zip artifact) and replace the files in your Gem or Drive folder.
2. **From Any Terminal (Zero Dependencies)**:

```bash
# Check a downloaded or Google Drive-synced folder against live GitHub main:
python3 scripts/sync_gemini_bundle.py --check-remote --bundle-dir /path/to/gemini-sync

# Verify inside a local clone that gemini-sync/ matches canonical source files:
python3 scripts/sync_gemini_bundle.py --verify
```

## Synced Files & Canonical GitHub Backlinks

| Category | Bundle File | Canonical Source | Source SHA-256 | GitHub Links |
| :--- | :--- | :--- | :--- | :--- |
| `context` | `01_GEMINI_CLI_CONTEXT.md` | `GEMINI.md` | `f814f916de8c31d6` | [source](https://github.com/JimKrider/trip-sitter/blob/main/GEMINI.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/GEMINI.md) |
| `doc` | `doc__ARCHITECTURE.md` | `docs/ARCHITECTURE.md` | `3f742f511fcb88d2` | [source](https://github.com/JimKrider/trip-sitter/blob/main/docs/ARCHITECTURE.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/docs/ARCHITECTURE.md) |
| `agent` | `agent__trip-builder.md` | `agents/trip-builder.md` | `b65284d7f8f18e75` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-builder.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-builder.md) |
| `agent` | `agent__trip-docs.md` | `agents/trip-docs.md` | `b2dfe9629313b49c` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-docs.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-docs.md) |
| `agent` | `agent__trip-ops.md` | `agents/trip-ops.md` | `5c5f0dda5bd2fb9d` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-ops.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-ops.md) |
| `agent` | `agent__trip-paradox.md` | `agents/trip-paradox.md` | `2921810348ac0ee7` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-paradox.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-paradox.md) |
| `agent` | `agent__trip-proof.md` | `agents/trip-proof.md` | `693560b6ad8b5ec8` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-proof.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-proof.md) |
| `agent` | `agent__trip-quant.md` | `agents/trip-quant.md` | `a6430905f8c90cce` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-quant.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-quant.md) |
| `agent` | `agent__trip-sitter.md` | `agents/trip-sitter.md` | `e2c433d5017a6e66` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sitter.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-sitter.md) |
| `agent` | `agent__trip-sync.md` | `agents/trip-sync.md` | `5868cc40bf8a08bd` | [source](https://github.com/JimKrider/trip-sitter/blob/main/agents/trip-sync.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/agents/trip-sync.md) |
| `skill` | `skill__trip-brief.md` | `skills/trip-brief/SKILL.md` | `52a44f9a71a1eab3` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-brief/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-brief/SKILL.md) |
| `skill` | `skill__trip-build.md` | `skills/trip-build/SKILL.md` | `ddf2d22bb4fe5187` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-build/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-build/SKILL.md) |
| `skill` | `skill__trip-check.md` | `skills/trip-check/SKILL.md` | `2aa1c2fc1f3e7b5f` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-check/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-check/SKILL.md) |
| `skill` | `skill__trip-draft.md` | `skills/trip-draft/SKILL.md` | `162cb0e9fea8e439` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-draft/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-draft/SKILL.md) |
| `skill` | `skill__trip-drift.md` | `skills/trip-drift/SKILL.md` | `bb1c2a7ece6584e8` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-drift/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-drift/SKILL.md) |
| `skill` | `skill__trip-map.md` | `skills/trip-map/SKILL.md` | `48997bfe6451e35c` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-map/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-map/SKILL.md) |
| `skill` | `skill__trip-resolve.md` | `skills/trip-resolve/SKILL.md` | `5f1209238be05a3c` | [source](https://github.com/JimKrider/trip-sitter/blob/main/skills/trip-resolve/SKILL.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/skills/trip-resolve/SKILL.md) |
| `standard` | `standard__architecture-spec.md` | `resources/standards/architecture-spec.md` | `f69e861b740377e9` | [source](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/architecture-spec.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/architecture-spec.md) |
| `standard` | `standard__grounding-ledger.md` | `resources/standards/grounding-ledger.md` | `6fe419bdbfad050f` | [source](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/grounding-ledger.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/grounding-ledger.md) |
| `standard` | `standard__implementation-plan.md` | `resources/standards/implementation-plan.md` | `79ab6bf9d56fa898` | [source](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/implementation-plan.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/implementation-plan.md) |
| `standard` | `standard__quantitative-spec.md` | `resources/standards/quantitative-spec.md` | `7986b48ac10ee86e` | [source](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/quantitative-spec.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/quantitative-spec.md) |
| `pack` | `pack__finance-crypto.md` | `resources/standards/packs/finance-crypto.md` | `2dbd1e7e189689d3` | [source](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/packs/finance-crypto.md) / [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/packs/finance-crypto.md) |
