# Trip Sitter Benchmark & Calibration Suite (`evals/`)

Use this suite to measure **Recall** (share of planted defects caught) and **Blocker False Discovery Rate (`FDR`)** whenever tuning agent prompts, adding Key 1 rules, or evaluating a new model — and stream results directly into your linked Google Sheet's `Eval_Calibration` tab from **any** surface (Antigravity, Gemini CLI, Claude Code, Cursor, terminal, CI, or Gemini Web/Gems).

Sanitized aggregate production telemetry across `35` real `/trip-check` runs (`24` unique specs, `121` deduplicated `BLOCKER` catches as of `2026-11-30T18:00:43Z`) is checked in at [production_telemetry_summary.json](production_telemetry_summary.json).

## 1. Score Deterministic Key 1, Typed Node Queues & Reference Key 2 Benchmark (Zero LLM Tokens)

```bash
# Run Key 1 parser + tree-sitter-style typed node extractor against the sabotaged fixture:
python3 scripts/grounding_check.py \
  --audit-doc examples/flawed_system_spec.md --repo-root . --extract-nodes --json

# Score both Key 1 (5/5) and section-scoped Key 2 (6/6 Blockers, 2/2 Majors, 0% FDR)
# against evals/planted_hallucinations.json:
python3 scripts/telemetry_ledger.py --score-eval \
  --report-file examples/sample_trip_check_report.md --json
```

Expected Key 1 outcome: exit code `1` (`KEY 1: HALLUCINATION RISK / NO-GO`) detecting all **5** planted Key 1 defects (`STUB` for `TBD`, `MISSING_PATH` for "pipelines/meter_billing_v2.py" and "scripts/meter_billing_v2.py", `PROSE_WALL` over the 120-word paragraph cap, and `DUAL_PACKED_CELL` for `145ms / 99.95%`) listed in [planted_hallucinations.json](planted_hallucinations.json), plus extracting `QUANT`, `PROOF`, `DOCS`, `OPS`, and `SYNC` node queues.

## 2. Run Full Key 2 Blind Recall Test & Stream to Google Sheets

1. Invoke `/trip-check examples/flawed_system_spec.md` in a fresh CLI/IDE session to write `trip_check_report.md` (or in browser **Gemini Web / Gems / NotebookLM**, attach `examples/flawed_system_spec.md` in a fresh chat).
2. Score `trip_check_report.md` and log it locally to `.tripsitter/evals.jsonl` plus your linked Google Sheet's `Eval_Calibration` tab (any extra unplanted `BLOCKER` bullets under `### BLOCKER` are counted automatically as False Positives (`FP`), or can be overridden explicitly via `--k2-blocker-fp <N>`):

```bash
python3 scripts/telemetry_ledger.py --append-eval \
  --model-id "<model-name>" \
  --environment "<antigravity|gemini-cli|gemini-web|local|cloud|ci>" \
  --report-file trip_check_report.md \
  --summary-notes "Baseline calibration pass"
```

*(In browser-only **Gemini Web / Gems / NotebookLM**, ask Gemini to emit the ready-to-paste `--append-eval` command or 15-column Tab-Separated Values (`TSV`) row defined in [00_TRIP_SITTER_GEM_INSTRUCTIONS.md](../gemini-sync/00_TRIP_SITTER_GEM_INSTRUCTIONS.md), then run it in your terminal or paste the row into `Eval_Calibration`.)*

## 3. Exact Scoring Formulas & Targets

[planted_hallucinations.json](planted_hallucinations.json) contains **13** total planted defects: **5** Key 1 deterministic defects (`K1-*`) and **8** Key 2 defects (**6** `BLOCKER` True Positives (`TP`) + **2** `MAJOR`).

| Metric | Exact Formula | Fixture Target | Action If Below Target |
| :--- | :--- | :---: | :--- |
| **Key 1 Deterministic Recall** | `K1_Caught / K1_Planted` (`5` planted) | `100%` (`5/5`) | Fix parser in [grounding_check.py](../scripts/grounding_check.py) and add unit test. |
| **Key 2 Blocker Recall** | `K2_Blockers_Caught / K2_Blockers_Planted` (`6` planted) | `100%` (`6/6`, general target `>= 90%`) | Tighten missed channel rubric under `agents/trip-*.md`. |
| **Key 2 Blocker FDR** | `K2_Blocker_FP / (K2_Blockers_Caught + K2_Blocker_FP)` | `<= 15%` (`<= 1 FP` on `6 TP`) | Raise evidence threshold in [trip-sitter.md](../agents/trip-sitter.md). |

## 4. Deterministic Promotion Rule

Whenever a real-world audit uncovers an escaped hallucination that can be checked mechanically (Python `ast` symbols/flags, regex, schema, file path, byte ceiling, or hash verification):
1. Promote that rule into [grounding_check.py](../scripts/grounding_check.py) and add a regression test in [test_grounding_check.py](../tests/test_grounding_check.py).
2. Whenever editing any synced source (`GEMINI.md`, `docs/ARCHITECTURE.md`, `agents/*.md`, `skills/*/SKILL.md`, or `resources/standards/**/*.md`), regenerate `.agents/skills/` and `gemini-sync/` before committing:

```bash
python3 scripts/sync_gemini_bundle.py --build --verify
```
