# Trip Sitter Benchmark & Calibration Suite (`evals/`)

Use this suite to measure **Recall** (share of planted defects caught) and **Blocker False Discovery Rate (`FDR`)** whenever tuning agent prompts, adding Key 1 rules, or evaluating a new model — and stream results directly into your linked Google Sheet's `Eval_Calibration` tab from **any** surface (Antigravity, Gemini CLI, terminal, CI, or Gemini Web/Gems).

## 1. Score Deterministic Key 1 Benchmark (Zero LLM Tokens)

```bash
# Run Key 1 parser directly:
python3 scripts/grounding_check.py --audit-doc examples/flawed_system_spec.md --repo-root . --json

# Or score Key 1 automatically against evals/planted_hallucinations.json:
python3 scripts/telemetry_ledger.py --score-eval --json
```

Expected Key 1 outcome: exit code `1` (`KEY 1: HALLUCINATION RISK / NO-GO`) detecting all **5** planted Key 1 defects (`STUB` for `TBD`, `MISSING_PATH` for "pipelines/meter_billing_v2.py" and "scripts/meter_billing_v2.py", `PROSE_WALL` over the 120-word paragraph cap, and `DUAL_PACKED_CELL` for `145ms / 99.95%`) listed in [planted_hallucinations.json](planted_hallucinations.json).

## 2. Run Full Key 2 Blind Recall Test & Stream to Google Sheets

1. Invoke `/trip-check examples/flawed_system_spec.md` in a fresh session (Antigravity, Gemini CLI, or Gemini Gem) to produce `trip_check_report.md`.
2. Score the report and log it locally to `.tripsitter/evals.jsonl` plus your linked Google Sheet's `Eval_Calibration` tab (via Webhook, Google Sheets REST v4, or Antigravity `gsheets`):

```bash
python3 scripts/telemetry_ledger.py --append-eval \
  --model-id "<model-name>" \
  --environment "<antigravity|gemini-cli|gemini-web|ci|local>" \
  --report-file trip_check_report.md \
  --k2-blocker-fp 0 \
  --summary-notes "Baseline calibration pass"
```

*(If running in browser-only **Gemini Web / Gems / NotebookLM**, ask Gemini to emit the ready-to-paste `--append-eval` command or TSV row from `00_TRIP_SITTER_GEM_INSTRUCTIONS.md`, then run it in your terminal or paste the row into `Eval_Calibration`.)*

## 3. Exact Scoring Formulas & Targets

[planted_hallucinations.json](planted_hallucinations.json) contains **13** total planted defects: **5** Key 1 deterministic defects (`K1-*`) and **8** Key 2 defects (**6** `BLOCKER` + **2** `MAJOR`).

| Metric | Exact Formula | Fixture Target | Action If Below Target |
| :--- | :--- | :---: | :--- |
| **Key 1 Deterministic Recall** | `K1_Caught / K1_Planted` (`5` planted) | `100%` (`5/5`) | Fix parser in [grounding_check.py](../scripts/grounding_check.py) and add unit test. |
| **Key 2 Blocker Recall** | `K2_Blockers_Caught / K2_Blockers_Planted` (`6` planted) | `100%` (`6/6`, general target `>= 90%`) | Tighten missed channel rubric under `agents/trip-*.md`. |
| **Key 2 Blocker FDR** | `K2_Blocker_FP / (K2_Blockers_Caught + K2_Blocker_FP)` | `<= 15%` (`<= 1 FP` on `6` TP) | Raise evidence threshold in [trip-sitter.md](../agents/trip-sitter.md). |

## 4. Deterministic Promotion Rule

Whenever a real-world audit uncovers an escaped hallucination that can be checked mechanically (regex, schema, file path, byte ceiling, or hash verification):
1. Promote that rule into [grounding_check.py](../scripts/grounding_check.py) and add a regression test in [test_grounding_check.py](../tests/test_grounding_check.py).
2. If you edited any `agents/*.md` or `skills/*/SKILL.md` file while calibrating, regenerate `gemini-sync/` before committing:

```bash
python3 scripts/sync_gemini_bundle.py --build --verify
```
