<p align="center">
  <img src="assets/logo.svg" width="112" height="112" alt="Trip Sitter Logo">
</p>

<h1 align="center">Trip Sitter</h1>

<p align="center">
  <strong>Everyone calls made-up AI outputs "hallucinations" -- nobody hired a Trip Sitter for the model.</strong><br>
  Two-Key deterministic grounding and five blind reality checks for specs, code, docs, and quantitative models.
</p>

<p align="center">
  <a href="https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml"><img src="https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml/badge.svg" alt="Trip Sitter Key 1 CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-Apache%202.0-blue.svg" alt="Apache 2.0 License"></a>
</p>

---

## Why Trip Sitter Exists

Like `tree-sitter` parses syntax trees deterministically, **Trip Sitter** parses hallucinations deterministically. Long AI sessions suffer from anchoring bias, sycophancy, invented file paths, nonexistent CLI flags, prompt-side mental math, and silent doc-vs-code drift.

Trip Sitter enforces **Two-Key Grounding** before any spec, architecture doc, or quantitative model ships:

- **Key 1 -- Deterministic Gate ([scripts/grounding_check.py](scripts/grounding_check.py))**: Zero-dependency Python CLI validating plugin manifests, `<= 8,192 B` skill context ceilings, broken relative links, missing repo file paths (with `--ignore-glob` / `.tripsitterignore` for runtime state files), unresolved stubs, dual-packed numeric table cells, prose walls, and SHA-256 hash-chained decision ledgers.
- **Key 2 -- Five Blind Grounding Checks (`trip-sitter` + 5 Zero-History Agents)**: Strictly read-only subagents spawned with zero prior conversation history across five orthogonal hallucination classes. Any single `BLOCKER` or `NOT_RUN` required channel blocks authorization.
- **Isolated Worktree Execution (`/trip-build`)**: Once both keys turn (`GROUNDED -- TWO-KEY GO`), `trip-builder` partitions the approved plan into `0%` file-overlap Git worktree slices, tests each slice deterministically, and gates merge with final `PROOF` + `SYNC` audits.

---

## The Five Hallucination Classes (`Key 2`)

| Channel | Agent | Hallucination Mode Targeted |
| :-: | :--- | :--- |
| **1. QUANT** | [trip-quant](agents/trip-quant.md) | Unit/scale mismatches (`ms` vs. `s`, `KiB` vs. `KB`, `$1,000` vs. `$1`), time-window conflation, denominator and double-counting errors, float precision traps, and stale constants. |
| **2. PROOF** | [trip-proof](agents/trip-proof.md) | Prompt-side LLM mental math, invented file paths, nonexistent CLI flags/symbols, schema/type drift, missing primary sources, and concurrency/idempotency gaps. |
| **3. DOCS** | [trip-docs](agents/trip-docs.md) | Internal contradictions across sections, corrupted edits, undefined jargon/acronyms, crammed multi-metric cells, prose walls, and promotional fluff. |
| **4. OPS** | [trip-ops](agents/trip-ops.md) | YAGNI over-engineering, auth/trust boundary gaps, unmade decisions punted to builders, multi-writer cadence collisions, cost/quota ceilings, and missing rollback plans. |
| **5. SYNC** | [trip-sync](agents/trip-sync.md) | Cross-surface reality drift across docs, manifests, tests, CI workflows, configs, and downstream consumers. |

Supporting orchestration agents: [trip-sitter](agents/trip-sitter.md) (Two-Key synthesizer enforcing strict `NOT_RUN` honesty), [trip-paradox](agents/trip-paradox.md) (TRIZ contradiction solver), and [trip-builder](agents/trip-builder.md) (isolated Git-worktree foreman).

---

## Quickstart

### 1. Antigravity Cloud / Remote Projects (Zero-Duplication Auto-Discovery)
Trip Sitter ships `.agents/skills.json` and `.agents/agents.json` at the repository root.
1. Open your Remote Project in Antigravity and go to **Project Settings > Resources > Add Resource > GitHub**.
2. Attach **`JimKrider/trip-sitter`** alongside your working repository.
3. All 7 `/trip-*` slash commands and 8 subagents load automatically inside your cloud sessions.

### 2. Antigravity CLI & App (Local Install)
```bash
agy plugin install https://github.com/JimKrider/trip-sitter
```

### 3. Run Key 1 Deterministic Checks Locally
```bash
# Strict plugin, manifest, link, byte-budget, and hygiene check:
python3 scripts/grounding_check.py --strict

# Audit any Markdown spec or doc deterministically
# (pass repeatable --ignore-glob or add a repo-root .tripsitterignore for runtime state files):
python3 scripts/grounding_check.py --audit-doc docs/ARCHITECTURE.md --ignore-glob "tmp/*"

# Seal a resolved decision into a SHA-256 hash-chained ledger and verify it:
python3 scripts/grounding_check.py --seal-block \
  --ledger GROUNDING_LEDGER.md \
  --doc docs/ARCHITECTURE.md \
  --summary "Verified architecture spec and locked Key 1 tests."
python3 scripts/grounding_check.py --verify-ledger GROUNDING_LEDGER.md
```

---

## Slash Commands (`<= 8,192 B` Each)

| Command | Purpose | Primary Output |
| :--- | :--- | :--- |
| **`/trip-check`** | Flagship Two-Key audit (`quick`, `full`, `quorum`, or `--only quant,proof`) | `trip_check_report.md` |
| **`/trip-brief`** | Pre-mortem concept stress-test (`QUANT`, `OPS`, `DOCS`, `PARADOX`) | `concepts_brief.md` |
| **`/trip-draft`** | Section-by-section grounded spec authoring | `design_spec.md` |
| **`/trip-resolve`** | Remediate blockers and seal a SHA-256 block into the ledger | `GROUNDING_LEDGER.md` |
| **`/trip-build`** | `0%` file-overlap parallel Git-worktree execution + final parity audit | Verified branch / PR |
| **`/trip-drift`** | Compare checked-in docs and manifests against live repo files | `trip_drift_report.md` |
| **`/trip-map`** | Generate contract-oriented directory `README.md` blueprints | Directory `README.md` |

---

## Sample `/trip-check` Verdict

```text
FINAL VERDICT: HALLUCINATING -- NO-GO
KEY 1 (grounding_check.py): NO-GO (5 findings) | DOC SHA-256: <sha256>
KEY 2 (Blind Panel): 5/5 Reported (0 NOT_RUN) | 6 BLOCKER | 2 MAJOR | 0 NIT

[BLOCKER | QUANT] Section 2 adds 500ms + 30s as "530s" (1,000x unit-scale break).
[BLOCKER | PROOF] Cited script `pipelines/meter_billing_v2.py` does not exist on disk;
  SLA math is fabricated in prose with no backing script.
[BLOCKER | OPS]   Trusts client-supplied `tenant_id` headers directly and proposes
  Kubernetes + Kafka for 50 daily invoices with zero rollback plan.
```

---

## Architecture, Standards, Benchmarks & Attribution

- Full system design, Key 1 invariants, and SHA-256 ledger math: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Live before/after demo & planted-hallucination benchmark: [examples/flawed_system_spec.md](examples/flawed_system_spec.md), [examples/sample_trip_check_report.md](examples/sample_trip_check_report.md), [evals/README.md](evals/README.md)
- Universal standards: [resources/standards/architecture-spec.md](resources/standards/architecture-spec.md), [resources/standards/quantitative-spec.md](resources/standards/quantitative-spec.md), [resources/standards/implementation-plan.md](resources/standards/implementation-plan.md), [resources/standards/grounding-ledger.md](resources/standards/grounding-ledger.md)
- Optional domain packs: [resources/standards/packs/finance-crypto.md](resources/standards/packs/finance-crypto.md)
- License: [Apache 2.0](LICENSE) (see [NOTICE](NOTICE) for architectural inspiration attribution to the Elephant-Goldfish isolated-review paradigm).
