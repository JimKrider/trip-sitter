<!-- TRIP-SITTER-SYNC
source_path: resources/standards/grounding-ledger.md
source_sha256: 6fe419bdbfad050f03bc6d5de28f3bca90af20fbedf014e4c5cd1cb5e2fda00a
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/grounding-ledger.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/grounding-ledger.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [resources/standards/grounding-ledger.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/grounding-ledger.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/grounding-ledger.md) | **Source SHA-256**: `6fe419bdbfad050f` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Standard: SHA-256 Hash-Chained Grounding Ledger (`GROUNDING_LEDGER.md`)

`GROUNDING_LEDGER.md` is an append-only, tamper-evident Markdown ledger recording every resolved hallucination, modeling discrepancy, and architectural decision sealed via `/trip-resolve` and `scripts/grounding_check.py --seal-block`.

## Block Schema

Each appended block is separated by a horizontal rule (`---`) and contains deterministic key-value fields:

```markdown
## Block #001
- `timestamp_utc`: `2026-11-29T19:00:00Z`
- `prev_hash`: `GENESIS`
- `git_sha`: `a1b2c3d`
- `doc_path`: `docs/ARCHITECTURE.md`
- `doc_sha256`: `<64-hex-sha256>`
- `summary`: `<single-line summary of resolved findings and permanent regression guard>`
- `block_hash`: `<64-hex-sha256>`
```

## Deterministic Hash Formula

`block_hash` is computed as the lowercase hexadecimal `SHA-256` digest of the UTF-8 pipe-delimited canonical string:

```text
<block_number>|<timestamp_utc>|<prev_hash>|<git_sha>|<doc_path>|<doc_sha256>|<summary>
```

Running `python3 scripts/grounding_check.py --verify-ledger GROUNDING_LEDGER.md` recomputes every `block_hash` from Block `#001` forward, verifies `prev_hash` linkage across consecutive blocks, and exits non-zero if any historical entry has been modified, reordered, or truncated.
