<!-- TRIP-SITTER-SYNC
source_path: resources/standards/implementation-plan.md
source_sha256: 79ab6bf9d56fa89820293ead38d27db46b835e44def9f9177f02062ee8f59a00
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/implementation-plan.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/implementation-plan.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [resources/standards/implementation-plan.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/implementation-plan.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/implementation-plan.md) | **Source SHA-256**: `79ab6bf9d56fa898` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Standard: Implementation & Execution Plans

Every engineering implementation plan audited by Trip Sitter (`trip-ops` + `trip-proof`) and executed by `/trip-build` must be unambiguous enough that an engineer or isolated worker can execute it without guessing.

## 1. Mandatory Plan Sections
1. **Goal & Non-Goals**: Concise statement of scope and what is explicitly excluded.
2. **Exact File-Level Changes**: Every file marked `[NEW]`, `[MODIFY]`, or `[DELETE]` with exact repository-relative POSIX paths.
3. **Single-Writer Ownership & Worktree Slices**: When executing in parallel, assign every file path to strictly one slice (`0%` pairwise overlap).
4. **Operational Bounds**: Explicit byte/token ceilings, API/CI budget caps, retry bounds, idempotency/primary-key upsert rules, and compare-and-swap guards where applicable.
5. **Deterministic Verification Plan**: Exact copy-paste shell commands for automated tests, validators, and linters with clear pass criteria.
6. **Rollback Procedure**: Concrete steps to revert safely if a migration, workflow, or deployment fails mid-flight.

## 2. Prohibited Ambiguities
- Zero `TBD`, `TODO`, `FIXME`, or `PLACEHOLDER` markers in an approval-ready plan.
- Zero hand-waved directives (`handle errors appropriately`, `optimize performance`, `update related docs`) without specifying exact error handling, target thresholds, and exact downstream file paths.
