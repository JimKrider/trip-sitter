# Trip Sitter Benchmark & Calibration Suite (`evals/`)

Use this suite to measure **Recall** (percentage of planted hallucinations caught) and **Precision** (low false-positive rate) whenever tuning agent prompts or switching LLM models.

## 1. Run Deterministic Key 1 Benchmark

```bash
python3 scripts/grounding_check.py --audit-doc examples/flawed_system_spec.md --json
```

Expected Key 1 outcome: exit code `1` (`KEY 1: HALLUCINATION RISK / NO-GO`) detecting all 4 planted Key 1 defects (`STUB`, `MISSING_PATH`, `PROSE_WALL`, `DUAL_PACKED_CELL`) listed in [planted_hallucinations.json](planted_hallucinations.json).

## 2. Run Full Key 2 Blind Recall Test

Invoke `/trip-check examples/flawed_system_spec.md` in a fresh session and score the resulting `trip_check_report.md` against all 8 Key 2 planted defects in [planted_hallucinations.json](planted_hallucinations.json):

| Metric | Target | Action If Below Target |
| :--- | :---: | :--- |
| **Key 1 Deterministic Recall** | `100%` (`4/4`) | Fix parser in [grounding_check.py](../scripts/grounding_check.py) and add unit test. |
| **Key 2 Blocker Recall** | `>= 90%` | Tighten the missed channel's rubric under `agents/trip-*.md`. |
| **False-Positive Blocker Rate** | `<= 15%` | Raise the evidence threshold in [trip-sitter.md](../agents/trip-sitter.md). |

## 3. Deterministic Promotion Rule

Whenever a real-world audit uncovers an escaped hallucination that can be checked mechanically (regex, schema, file path, byte ceiling, or hash verification), promote that rule into [grounding_check.py](../scripts/grounding_check.py) and add a regression test in [test_grounding_check.py](../tests/test_grounding_check.py).
