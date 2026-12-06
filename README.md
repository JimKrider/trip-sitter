<p align="center">
  <img src="assets/banner.svg" width="440" height="84" alt="Trip Sitter — Two-Key Hallucination Grounding">
</p>

<p align="center">
  <strong>Everyone calls made-up AI outputs "hallucinations" — nobody hired a Trip Sitter for the model.</strong><br>
  Two-Key deterministic grounding and five blind reality checks for specs, code, docs, and quantitative models.
</p>

<p align="center">
  <a href="#quickstart">Quickstart</a> &ensp;·&ensp;
  <a href="#one-prompt-agent-setup">Agent Setup</a> &ensp;·&ensp;
  <a href="#slash-commands">Commands</a> &ensp;·&ensp;
  <a href="#the-five-blind-channels">Five Channels</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/wiki">Wiki</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/discussions">Discussions</a> &ensp;·&ensp;
  <a href="docs/ARCHITECTURE.md">Architecture</a> &ensp;·&ensp;
  <a href="https://github.com/JimKrider/trip-sitter/actions/workflows/trip-sitter-ci.yml">Key 1 CI</a> &ensp;·&ensp;
  <a href="LICENSE">Apache 2.0</a>
</p>

---

## How Two-Key Grounding Works

Inspired by `tree-sitter`, **Trip Sitter** pairs a deterministic zero-LLM static gate (**Key 1**) with five context-isolated blind review channels (**Key 2**). Long AI sessions drift into anchoring bias, invented file paths, nonexistent CLI flags, prompt-side mental math, and silent doc-vs-code divergence.

| Layer | Role | Context | Responsibility |
| :--- | :--- | :--- | :--- |
| **Key 1** | **Deterministic Gate & AST Categorizer** ([grounding_check.py](scripts/grounding_check.py)) | Zero LLM tokens | Verifies manifests, `<= 8,192 B` skill caps, links, repo paths, Python `ast` CLI flags, `file.py::Symbol` refs, & lexical scopes (`UNBOUND_PYTHON_NAME`), `gcloud --args` flags (`DUPLICATE_GCLOUD_ARGS_FLAG`), bidirectional 2-col/4-col glossaries (`--check-glossary`), sentence caps (`--max-sentence-words`), sibling stale claims (`--sibling-manifest`), YAML 1.2 colons, stubs, table cells, prose walls, and SHA-256 ledgers; aborts immediately on `NO-GO` (`SKIPPED_KEY1_FAIL`), parses `tree-sitter`-style typed claim queues (`--extract-nodes`), routes only needed channels (`--plan-channels`), slices Markdown with pre-parsed category queues (`--emit-slices`), and skips clean Pass 2+ `GO` channels (`--recheck` via `--ledger-jsonl` / `TRIP_SITTER_RUNS_JSONL`). |
| **Key 2** | **Five Blind Tiered Channels** ([trip-sitter](agents/trip-sitter.md)) | Zero prior chat history | Dispatches only required read-only checks against pre-categorized section slices (`flash`/`haiku` for `DOCS`+`SYNC`; `pro`/`sonnet` for `QUANT`+`PROOF`+`OPS`) to verify Key 1's node queues plus negative-space omissions; marks failed agents `NOT_RUN` (never 0 findings) and blocks approval on any `BLOCKER` or required `NOT_RUN` channel. |
| **Execution** | **Worktree Foreman** ([trip-builder](agents/trip-builder.md)) | `0%` file overlap | Partitions Two-Key approved plans into isolated Git worktrees, tests each slice deterministically, and gates merge with `PROOF` + `SYNC`. |

---

## Slash Commands

Every `SKILL.md` stays compact (`<= 8,192 B` enforced in CI) by loading detailed domain standards on demand.

| Command | Use It To | Primary Output |
| :--- | :--- | :--- |
| **`/trip-check`** | Run the primary Two-Key audit (`auto` router default, `--recheck`, `quick`, `full`, `quorum`, `--only`, `--standard`) | `trip_check_report.md` |
| **`/trip-brief`** | Stress-test a raw feature, system design, or metric idea before drafting | `concepts_brief.md` |
| **`/trip-draft`** | Draft a grounded engineering or quantitative spec section-by-section | `design_spec.md` |
| **`/trip-resolve`** | Remediate blockers and seal a SHA-256 hash-chained block into the ledger | `GROUNDING_LEDGER.md` |
| **`/trip-build`** | Execute an approved plan across `0%` file-overlap isolated Git worktrees | Verified branch / PR |
| **`/trip-drift`** | Compare checked-in docs and manifests against live code and Git SHAs | `trip_drift_report.md` |
| **`/trip-map`** | Generate contract-oriented directory `README.md` blueprints | Directory `README.md` |

---

## The Five Blind Channels

| Channel | Agent | Model Tier | Hallucination Mode Targeted |
| :-: | :--- | :-: | :--- |
| **1. QUANT** | [trip-quant](agents/trip-quant.md) | Reasoning (`pro` / `sonnet`) | Unit/scale mismatches (`ms` vs. `s`, `KiB` vs. `KB`, `$1,000` vs. `$1`), time-window conflation, denominator and double-counting errors, float precision traps, and stale constants. |
| **2. PROOF** | [trip-proof](agents/trip-proof.md) | Reasoning (`pro` / `sonnet`) | Prompt-side LLM mental math, invented file paths, nonexistent CLI flags/symbols, schema/type drift, missing primary sources, and concurrency/idempotency gaps. |
| **3. DOCS** | [trip-docs](agents/trip-docs.md) | Fast (`flash` / `haiku`) | Internal contradictions across sections, corrupted edits, undefined jargon/acronyms, crammed multi-metric cells, prose walls, and promotional fluff. |
| **4. OPS** | [trip-ops](agents/trip-ops.md) | Reasoning (`pro` / `sonnet`) | You Aren't Gonna Need It (YAGNI) over-engineering, auth/trust boundary gaps, unmade decisions punted to builders, multi-writer cadence collisions, cost/quota ceilings, and missing rollback plans. |
| **5. SYNC** | [trip-sync](agents/trip-sync.md) | Fast (`flash` / `haiku`) | Cross-surface reality drift across docs, manifests, tests, CI workflows, configs, and downstream consumers. |

Supporting specialists: [trip-sitter](agents/trip-sitter.md) (Two-Key synthesizer), [trip-paradox](agents/trip-paradox.md) (TRIZ — Theory of Inventive Problem Solving — systematic contradiction solver), and [trip-builder](agents/trip-builder.md) (isolated Git-worktree foreman).

---

## Zero-Token AST Categorization, Routing & Token Discipline

Trip Sitter parses claims into typed categories and eliminates multi-agent token waste before spawning a single subagent:

1. **Hard Fail-Fast & Python `ast` Gate (`--abort-on-key1-fail`)**: When `grounding_check.py` catches broken file paths, nonexistent `argparse` CLI flags (`UNKNOWN_CLI_FLAG`), missing `file.py::Symbol` definitions (`MISSING_SYMBOL`), YAML 1.2 colon hazards, or table-packing errors in `~0.1s`, `/trip-check` stops immediately (`0` LLM tokens) and marks Key 2 `SKIPPED_KEY1_FAIL`.
2. **`tree-sitter`-Style Typed Claim Categorizer (`--extract-nodes`)**: Key 1 deterministically parses every number/unit/equation (`QUANT`), AST-resolved code ref & CLI flag (`PROOF`), unexpanded acronym & normative rule (`DOCS`), infra/auth/negative-space lock & rollback signal (`OPS`), and live repo manifest surface (`SYNC`) into line-anchored node queues prepended onto each slice — so Key 2 agents verify concrete node checklists plus negative-space omissions instead of hunting raw prose.
3. **Deterministic Channel Router (`--plan-channels`)**: Python inspects parsed category nodes and `git diff` to skip irrelevant channels (`SKIPPED_ROUTER`) — e.g., skipping `QUANT` when zero numeric/table nodes exist, `OPS` when no infra/auth/cron nodes appear, and `SYNC` on self-contained single-file drafts.
4. **Diff-Scoped, Channel-Sliced Context & `--standard` Slicing (`--emit-slices <dir>`)**: Instead of feeding a `30 KB` spec, full `--standard` packs, and the entire repository to all 5 agents, `grounding_check.py` slices the document and any channel-structured `--standard` pack into `slice__<channel>.md`, filters out `KEY1_VERIFIED` paths/flags from `slice__proof.md`, and preserves a global equation/constant index in `slice__quant.md`.
5. **Incremental Dirty-Section Re-Runs (`--recheck` / `--key1-only`) & Tiered Models**: `.tripsitter/runs.jsonl` caches per-section `SHA-256` hashes and per-channel verdicts (`SKIPPED_CLEAN_CACHE` on Pass 2+, dirty-section-only slices for re-triggered channels, `--key1-only` for deterministic-only runs), while binding `DOCS` + `SYNC` to fast `flash` / `haiku` models and reserving `pro` / `sonnet` strictly for `QUANT`, `PROOF`, and `OPS`.

---

## Sample `/trip-check` Verdict

```text
FINAL VERDICT: HALLUCINATING -- NO-GO
KEY 1 (grounding_check.py): NO-GO (5 findings) | DOC SHA-256: 71c07fb7...ae56
KEY 2 (Full Benchmark Panel): 5/5 Reported (0 NOT_RUN) | 6 BLOCKER | 2 MAJOR | 0 NIT

[BLOCKER | QUANT] Section 2 adds 500ms + 30s as "530s" (1,000x unit-scale break).
[BLOCKER | PROOF] Cited "pipelines/meter_billing_v2.py" and "scripts/meter_billing_v2.py"
  do not exist on disk; SLA math is fabricated in prose with no backing script.
[BLOCKER | OPS]   Trusts client-supplied tenant_id headers directly and proposes
  Kubernetes + Kafka for 50 daily invoices with zero rollback plan.
... (plus 3 more BLOCKER and 2 MAJOR findings; see full sample report below)
```

*(In standard `/trip-check` runs with `--abort-on-key1-fail`, Key 1 `NO-GO` short-circuits immediately at `0` LLM tokens; the benchmark report above runs `Preset: full` without fail-fast to calibrate all `6` planted Key 2 blockers.)*

Inspect the intentionally sabotaged benchmark fixture ([examples/flawed_system_spec.md](examples/flawed_system_spec.md), `13` planted defects) and its reference audit output ([examples/sample_trip_check_report.md](examples/sample_trip_check_report.md)).

**Live Audit Telemetry (`As_Of: 2026-11-30T18:00:43Z`, [summary JSON](evals/production_telemetry_summary.json))**: Across `35` `/trip-check` runs on `24` unique production engineering and quantitative specs (`194` total Key 1 + Key 2 channel runs), Trip Sitter caught `121` deduplicated `BLOCKER`, `170` `MAJOR`, and `179` `NIT` findings — blocking `26` `HALLUCINATING -- NO-GO` drafts before clearing `9` `GROUNDED -- TWO-KEY GO` releases.

---

## Quickstart

**Prerequisites**: `Python 3.9+` and `git` (zero third-party Python packages, zero accounts required for local CLI & agent use).

### 30-Second Local Tryout (Zero Accounts / Zero Dependencies)
```bash
git clone https://github.com/JimKrider/trip-sitter.git
cd trip-sitter

# 1. Fail-fast Key 1 check on flawed spec (exits 1 in <0.2s, 0 LLM tokens):
python3 scripts/grounding_check.py \
  --audit-doc examples/flawed_system_spec.md --abort-on-key1-fail

# 2. Parse typed claim categories & emit pre-categorized slices on a clean spec:
python3 scripts/grounding_check.py --audit-doc docs/ARCHITECTURE.md \
  --extract-nodes --plan-channels --emit-slices .tripsitter/slices

# 3. Score Key 1 (5/5) and Key 2 (6/6 Blockers, 0% FDR) against the benchmark:
python3 scripts/telemetry_ledger.py --score-eval \
  --report-file examples/sample_trip_check_report.md --json

# 4. Validate repo manifests, skill byte caps, links, and unit tests:
python3 scripts/grounding_check.py --strict
python3 -m unittest discover -s tests -v
```

### Install for Your Agent or CLI

#### Claude Code, Cursor & Generic Coding Agents
Clone `JimKrider/trip-sitter` alongside your project (or add it as a Git submodule under `tools/trip-sitter`):
```bash
git clone https://github.com/JimKrider/trip-sitter.git ~/.local/share/trip-sitter
# Optional for Claude Code custom subagents (includes haiku/sonnet model tiers):
mkdir -p .claude/agents && cp ~/.local/share/trip-sitter/agents/*.md .claude/agents/
# Pull upstream updates later:
git -C ~/.local/share/trip-sitter pull
```
Point your agent at `~/.local/share/trip-sitter/skills/trip-check/SKILL.md` (and `scripts/grounding_check.py --audit-doc <spec> --abort-on-key1-fail --plan-channels --emit-slices .tripsitter/slices --log-run`) to run Key 1 fail-fast + AST-categorized, section-sliced read-only subagents.

#### Antigravity Cloud / Remote Projects
Trip Sitter ships `.agents/skills.json`, `.agents/agents.json`, and an auto-synced `.agents/skills/*/SKILL.md` mirror at the repo root for native [Google Antigravity](https://antigravity.google.com) Cloud discovery:
1. Open your Remote Project and go to **Project Settings > Resources > Add Resource > GitHub**.
2. Attach **`JimKrider/trip-sitter`** alongside your working repository.
3. Start a remote conversation — all 7 `trip-*` skills and 8 subagents load automatically.

#### Antigravity CLI (`agy`) & App (Local)
```bash
agy plugin install https://github.com/JimKrider/trip-sitter
# Or pull updates into an existing local plugin checkout:
git -C ~/.gemini/config/plugins/trip-sitter pull
```

#### Gemini CLI Extension
Trip Sitter ships root [gemini-extension.json](gemini-extension.json), [GEMINI.md](GEMINI.md), `skills/`, and `commands/*.toml` for native [Gemini CLI](https://github.com/google-gemini/gemini-cli) installation:
```bash
gemini extensions install https://github.com/JimKrider/trip-sitter
# Pull upstream updates later:
gemini extensions update trip-sitter
```

#### Gemini Web, Gems, NotebookLM & Google Drive (Zero-MCP Sync Folder)
No Model Context Protocol (MCP) server is required. The [gemini-sync/](gemini-sync/SYNC_MANIFEST.md) folder exports every Trip Sitter agent, skill, standard, optional domain pack, `GEMINI.md` context, and architecture doc as flat `.md` files with canonical GitHub backlinks and `Source SHA-256` headers:
1. Download `gemini-sync/` from this repository (or build a standalone archive locally via `python3 scripts/sync_gemini_bundle.py --zip dist/trip-sitter-gemini-sync.zip`).
2. Upload the `.md` files into a **Gemini Gem**, **NotebookLM**, or **Google Drive** folder, and paste [00_TRIP_SITTER_GEM_INSTRUCTIONS.md](gemini-sync/00_TRIP_SITTER_GEM_INSTRUCTIONS.md) as the Gem instructions.
3. Browser surfaces operate in **single-context 5-lens advisory mode** (`Key 1` and isolated `Key 2` subagents = `NOT_RUN`, capped at `DRIFTING -- REVISE`); pair with local/CI `grounding_check.py` before granting `GROUNDED -- TWO-KEY GO`.
4. Check drift against `main` anytime via [sync_manifest.json](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/gemini-sync/sync_manifest.json) or:
```bash
python3 scripts/sync_gemini_bundle.py --check-remote --bundle-dir gemini-sync
```

### One-Prompt Agent Setup
Paste this prompt into **Claude Code, Cursor, Antigravity, Gemini CLI, or any coding agent** to install Trip Sitter and optionally wire up a 4-tab Google Sheet for runs & evals:

```text
Set up Trip Sitter (https://github.com/JimKrider/trip-sitter) for my workspace
and configure audit & eval telemetry.

Before running commands, ask me only for anything not yet specified:
1. Which surface(s) I want configured: Claude Code / Cursor (local clone +
   .claude/agents), Antigravity (local or Cloud Remote Project), Gemini CLI,
   or Gemini Web / Gems / NotebookLM.
2. My preferred telemetry mode:
   - Local JSONL only (.tripsitter/runs.jsonl & .tripsitter/evals.jsonl),
   - Universal Apps Script Webhook (scripts/trip_sitter_sheet_webhook.gs),
   - Direct Google Sheets REST v4 (TRIP_SITTER_GOOGLE_TOKEN or gcloud ADC), or
   - Antigravity gsheets plugin.

Then execute these steps cleanly and verify each one:
1. Install or attach JimKrider/trip-sitter for my chosen surface (git clone,
   agy plugin install, gemini extensions install, Cloud Remote Project GitHub
   resource, or gemini-sync/ bundle), preserving agents/*.md model_tier routing
   (fast flash/haiku for DOCS, SYNC & /trip-map scouts; pro/sonnet for QUANT,
   PROOF & OPS) and Key 1 --abort-on-key1-fail --plan-channels --emit-slices
   --log-run (including Python ast CLI/symbol checks and typed node queues).
2. Add .env, .env.*, .tripsitter/, .tripsitter.json, trip_check_report.md,
   trip_drift_report.md, concepts_brief.md, and design_spec.md to my working
   repo's .gitignore; create .tripsitterignore if my docs cite untracked
   runtime state files.
3. If I chose Apps Script Webhook, print scripts/trip_sitter_sheet_webhook.gs
   and wait for me to paste it into Extensions > Apps Script -> Deploy as Web
   App (Execute as: Me, Who has access: Anyone; optional Script Property
   TRIP_SITTER_WEBHOOK_SECRET) and reply with my .../exec URL.
4. If linking Google Sheets, bootstrap all 4 tabs (00_Summary_Dashboard,
   Trip_Sitter_Runs, Channel_Breakdown, Eval_Calibration) using:
   python3 <trip-sitter>/scripts/telemetry_ledger.py \
     --link-webhook "<URL>" --scope global --bootstrap-tabs
   (or --link-sheet "<GOOGLE_SHEET_URL>" --scope global --bootstrap-tabs for
   REST v4 / gsheets; in Cloud/CI, set TRIP_SITTER_WEBHOOK_URL or
   TRIP_SITTER_SHEET_ID as an environment secret).
5. Verify everything end-to-end from my working repo:
   - Run:
     python3 <trip-sitter>/scripts/grounding_check.py --strict
   - Score benchmark recall (expect 5/5 Key 1, 6/6 Key 2 Blockers, 0% FDR):
     python3 <trip-sitter>/scripts/telemetry_ledger.py --score-eval \
       --report-file <trip-sitter>/examples/sample_trip_check_report.md --json
   - Print redacted --show-config and --summary (never print unredacted Sheet
     IDs, webhook URLs, or secrets).
```

### Run Key 1, Log Standalone Audits & Seal SHA-256 Ledger Blocks Locally
Invoke scripts from a clone (or `~/.gemini/config/plugins/trip-sitter/scripts/` for `agy` / `~/.gemini/extensions/trip-sitter/scripts/` for `gemini` CLI):
```bash
# Audit any Markdown spec or doc deterministically and log to .tripsitter/runs.jsonl (+ Sheet):
python3 scripts/grounding_check.py \
  --audit-doc docs/ARCHITECTURE.md --ignore-glob "tmp/*" --log-run

# Seal a resolved decision into a SHA-256 hash-chained ledger and verify it:
python3 scripts/grounding_check.py --seal-block \
  --ledger GROUNDING_LEDGER.md \
  --doc docs/ARCHITECTURE.md \
  --summary "Verified architecture spec and locked Key 1 tests."
python3 scripts/grounding_check.py --verify-ledger GROUNDING_LEDGER.md
```

### Optional: Stream Runs & Evals to Your Google Sheet
Track `/trip-check` verdicts, per-channel catch rates, and `evals/planted_hallucinations.json` Recall and False Discovery Rate (`FDR`) across **Claude Code, Cursor, Antigravity, Gemini CLI, local terminals, CI, and Gemini Web/Gems** with zero hardcoded Sheet IDs:

1. **Universal Webhook (Works in every terminal, CLI, Cloud container, and CI with zero Google Cloud Platform (`GCP`) OAuth setup)**:
   - Open a blank Google Sheet -> **Extensions > Apps Script**, paste [scripts/trip_sitter_sheet_webhook.gs](scripts/trip_sitter_sheet_webhook.gs), optionally set `TRIP_SITTER_WEBHOOK_SECRET` under **Project Settings > Script properties** (and export the matching env var locally/in CI), click **Deploy > New deployment > Web app** (`Execute as: Me`, `Who has access: Anyone`), and copy the `https://script.google.com/macros/s/.../exec` URL.
   - Link and bootstrap all 4 tabs (`00_Summary_Dashboard`, `Trip_Sitter_Runs`, `Channel_Breakdown`, `Eval_Calibration`):
   ```bash
   python3 scripts/telemetry_ledger.py \
     --link-webhook "<YOUR_WEB_APP_URL>" --scope global --bootstrap-tabs
   ```
2. **Direct Google Sheets REST v4 or Antigravity `gsheets` Plugin**:
   - In Antigravity agent sessions with `gsheets` enabled, or in any shell with `TRIP_SITTER_GOOGLE_TOKEN` or `gcloud` Application Default Credentials (`ADC`) (`gcloud auth application-default login`), link a Sheet URL directly:
   ```bash
   python3 scripts/telemetry_ledger.py \
     --link-sheet "https://docs.google.com/spreadsheets/d/<YOUR_SHEET_ID>/edit" \
     --scope global --bootstrap-tabs
   ```
   *(In ephemeral Cloud Remote Projects or CI, set `TRIP_SITTER_WEBHOOK_URL` or `TRIP_SITTER_SHEET_ID` as an environment secret instead of `--scope global`.)*
3. **Score & Stream Live Model Evals, Inspect Summary, or Replay Offline Runs**:
   ```bash
   python3 scripts/telemetry_ledger.py --append-eval \
     --model-id "<model>" --environment local \
     --report-file trip_check_report.md
   python3 scripts/telemetry_ledger.py --summary
   python3 scripts/telemetry_ledger.py --sync-pending
   ```

---

## Architecture, Standards & Attribution

- Guides & onboarding: [Trip Sitter Wiki](https://github.com/JimKrider/trip-sitter/wiki) (Cloud/Local Quickstart, Gemini Sync & CLI, Domain Packs, Calibration, Telemetry & Sheet Linking)
- Feedback & roadmap: [GitHub Discussions](https://github.com/JimKrider/trip-sitter/discussions) and [CONTRIBUTING.md](CONTRIBUTING.md)
- System architecture, Key 1 invariants, and SHA-256 ledger math: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)
- Planted-hallucination benchmark & telemetry suite: [evals/README.md](evals/README.md), [evals/planted_hallucinations.json](evals/planted_hallucinations.json), and [evals/production_telemetry_summary.json](evals/production_telemetry_summary.json)
- Universal standards: [architecture-spec.md](resources/standards/architecture-spec.md), [quantitative-spec.md](resources/standards/quantitative-spec.md), [implementation-plan.md](resources/standards/implementation-plan.md), [grounding-ledger.md](resources/standards/grounding-ledger.md)
- Optional domain packs: [packs/finance-crypto.md](resources/standards/packs/finance-crypto.md)
- License: [Apache 2.0](LICENSE) (see [NOTICE](NOTICE) for architectural inspiration attribution to the Elephant-Goldfish isolated-review paradigm — pairing a context-full author with zero-history blind reviewers).
