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
