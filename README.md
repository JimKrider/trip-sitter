<p align="center">
  <img src="assets/banner.svg" width="440" height="84" alt="">
</p>

<p align="center">
  <strong>Everyone calls made-up AI outputs "hallucinations" — nobody hired a Trip Sitter for the model.</strong><br>
  Two-Key deterministic grounding and five blind reality checks for specs, code, docs, and quantitative models.
</p>

<p align="center">
  <a href="#slash-commands">Commands</a> &ensp;·&ensp;
  <a href="#the-five-blind-channels">Five Channels</a> &ensp;·&ensp;
  <a href="#quickstart">Quickstart</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/wiki">Wiki</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/discussions">Discussions</a> &ensp;·&ensp;
  <a href="docs/ARCHITECTURE.md">Architecture</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml">Key 1 CI</a> &ensp;·&ensp;
  <a href="LICENSE">Apache 2.0</a>
</p>

---

## How Two-Key Grounding Works

Like `tree-sitter` parses syntax trees deterministically, **Trip Sitter** parses hallucinations deterministically. Long AI sessions drift into anchoring bias, invented file paths, nonexistent CLI flags, prompt-side mental math, and silent doc-vs-code divergence.

| Layer | Role | Context | Responsibility |
| :--- | :--- | :--- | :--- |
| **Key 1** | **Deterministic Gate** ([grounding_check.py](scripts/grounding_check.py)) | Zero LLM tokens | Verifies manifests, `<= 8,192 B` skill budgets, broken links, missing repo paths, stubs, dual-packed numeric cells, prose walls, and SHA-256 ledger hashes. |
| **Key 2** | **Five Blind Channels** ([trip-sitter](agents/trip-sitter.md)) | Zero prior chat history | Runs five strictly read-only, orthogonal grounding checks in parallel; marks failed agents `NOT_RUN` (never 0 findings) and blocks approval on any `BLOCKER`. |
| **Execution** | **Worktree Foreman** ([trip-builder](agents/trip-builder.md)) | `0%` file overlap | Partitions Two-Key approved plans into isolated Git worktrees, tests each slice deterministically, and gates merge with `PROOF` + `SYNC`. |

---

## Slash Commands

Every `SKILL.md` stays compact (`<= 8,192 B` enforced in CI) by loading detailed domain standards on demand.

| Command | Use It To | Primary Output |
| :--- | :--- | :--- |
| **`/trip-check`** | Run the flagship Two-Key audit (`quick`, `full`, `quorum`, or `--only quant,proof`) | `trip_check_report.md` |
| **`/trip-brief`** | Stress-test a raw feature, system design, or metric idea before drafting | `concepts_brief.md` |
| **`/trip-draft`** | Draft a grounded engineering or quantitative spec section-by-section | `design_spec.md` |
| **`/trip-resolve`** | Remediate blockers and seal a SHA-256 hash-chained block into the ledger | `GROUNDING_LEDGER.md` |
| **`/trip-build`** | Execute an approved plan across `0%` file-overlap isolated Git worktrees | Verified branch / PR |
| **`/trip-drift`** | Compare checked-in docs and manifests against live code and Git SHAs | `trip_drift_report.md` |
| **`/trip-map`** | Generate contract-oriented directory `README.md` blueprints | Directory `README.md` |

---

## The Five Blind Channels

| Channel | Agent | Hallucination Mode Targeted |
| :-: | :--- | :--- |
| **1. QUANT** | [trip-quant](agents/trip-quant.md) | Unit/scale mismatches (`ms` vs. `s`, `KiB` vs. `KB`, `$1,000` vs. `$1`), time-window conflation, denominator and double-counting errors, float precision traps, and stale constants. |
| **2. PROOF** | [trip-proof](agents/trip-proof.md) | Prompt-side LLM mental math, invented file paths, nonexistent CLI flags/symbols, schema/type drift, missing primary sources, and concurrency/idempotency gaps. |
| **3. DOCS** | [trip-docs](agents/trip-docs.md) | Internal contradictions across sections, corrupted edits, undefined jargon/acronyms, crammed multi-metric cells, prose walls, and promotional fluff. |
| **4. OPS** | [trip-ops](agents/trip-ops.md) | YAGNI over-engineering, auth/trust boundary gaps, unmade decisions punted to builders, multi-writer cadence collisions, cost/quota ceilings, and missing rollback plans. |
| **5. SYNC** | [trip-sync](agents/trip-sync.md) | Cross-surface reality drift across docs, manifests, tests, CI workflows, configs, and downstream consumers. |

Supporting specialists: [trip-sitter](agents/trip-sitter.md) (Two-Key synthesizer), [trip-paradox](agents/trip-paradox.md) (TRIZ contradiction solver), and [trip-builder](agents/trip-builder.md) (isolated Git-worktree foreman).

---

## Sample `/trip-check` Verdict

```text
FINAL VERDICT: HALLUCINATING -- NO-GO
KEY 1 (grounding_check.py): NO-GO (4 findings) | DOC SHA-256: 71c07fb7...ae56
KEY 2 (Blind Panel): 5/5 Reported (0 NOT_RUN) | 6 BLOCKER | 2 MAJOR | 0 NIT

[BLOCKER | QUANT] Section 2 adds 500ms + 30s as "530s" (1,000x unit-scale break).
[BLOCKER | PROOF] Cited script "pipelines/meter_billing_v2.py" does not exist on disk;
  SLA math is fabricated in prose with no backing script.
[BLOCKER | OPS]   Trusts client-supplied tenant_id headers directly and proposes
  Kubernetes + Kafka for 50 daily invoices with zero rollback plan.
```

See the full live demo: [examples/flawed_system_spec.md](examples/flawed_system_spec.md) and [examples/sample_trip_check_report.md](examples/sample_trip_check_report.md).

---

## Quickstart

### Antigravity Cloud / Remote Projects
Trip Sitter ships `.agents/skills.json` and `.agents/agents.json` at the repo root for zero-duplication discovery.
1. Open your Remote Project and go to **Project Settings > Resources > Add Resource > GitHub**.
2. Attach **`JimKrider/trip-sitter`** alongside your working repository.
3. Start a remote conversation — all 7 `/trip-*` commands and 8 subagents load automatically.

### Antigravity CLI & App (Local)
```bash
agy plugin install https://github.com/JimKrider/trip-sitter
```

### Gemini CLI Extension
Trip Sitter ships root [gemini-extension.json](gemini-extension.json), [GEMINI.md](GEMINI.md), `skills/`, and `commands/*.toml` for native Gemini CLI installation:
```bash
gemini extensions install https://github.com/JimKrider/trip-sitter
# Pull upstream updates later:
gemini extensions update trip-sitter
```

### Gemini Web, Gems, NotebookLM & Google Drive (Zero-MCP Sync Folder)
No MCP server is required. The [gemini-sync/](gemini-sync/SYNC_MANIFEST.md) folder exports every Trip Sitter agent, skill, standard, and architecture doc as flat `.md` files with canonical GitHub backlinks and `Source SHA-256` headers:
1. Download `gemini-sync/` from the repository (or grab the `trip-sitter-gemini-sync` zip artifact from [Key 1 CI](https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml)).
2. Upload the `.md` files into a **Gemini Gem**, **NotebookLM**, or **Google Drive** folder, and paste [00_TRIP_SITTER_GEM_INSTRUCTIONS.md](gemini-sync/00_TRIP_SITTER_GEM_INSTRUCTIONS.md) as the Gem instructions.
3. Check whether your downloaded copy is out of sync with `main` anytime by comparing `bundle_tree_sha256` against [sync_manifest.json](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/gemini-sync/sync_manifest.json) or running:
```bash
python3 scripts/sync_gemini_bundle.py --check-remote --bundle-dir /path/to/gemini-sync
```

### Run Key 1 Deterministic Checks Locally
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

### Optional Run Telemetry & User-Linked Spreadsheet
Link your own Google Sheet URL (global across all repos or per-repo in `.tripsitter.json`) to track every `/trip-check` run, pass rate, and per-channel catch rate — with zero hardcoded IDs in any skill:

```bash
# Link any Google Sheets URL and bootstrap Dashboard / Runs / Channels tabs:
python3 scripts/telemetry_ledger.py \
  --link-sheet "https://docs.google.com/spreadsheets/d/<YOUR_SHEET_ID>/edit" \
  --scope global --bootstrap-tabs

# Inspect active config, print run history summary, or unlink anytime:
python3 scripts/telemetry_ledger.py --show-config
python3 scripts/telemetry_ledger.py --summary
python3 scripts/telemetry_ledger.py --unlink-sheet --scope global
```

---

## Architecture, Standards & Attribution

- Guides & onboarding: [Trip Sitter Wiki](https://github.com/JimKrider/trip-sitter/wiki) (Cloud/Local Quickstart, Domain Packs, Calibration)
- Feedback & roadmap: [GitHub Discussions](https://github.com/JimKrider/trip-sitter/discussions)
- System architecture, Key 1 invariants, and SHA-256 ledger math: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Planted-hallucination benchmark suite: [evals/README.md](evals/README.md) and [evals/planted_hallucinations.json](evals/planted_hallucinations.json)
- Universal standards: [architecture-spec.md](resources/standards/architecture-spec.md), [quantitative-spec.md](resources/standards/quantitative-spec.md), [implementation-plan.md](resources/standards/implementation-plan.md), [grounding-ledger.md](resources/standards/grounding-ledger.md)
- Optional domain packs: [packs/finance-crypto.md](resources/standards/packs/finance-crypto.md)
- License: [Apache 2.0](LICENSE) (see [NOTICE](NOTICE) for architectural inspiration attribution to the Elephant-Goldfish isolated-review paradigm).
