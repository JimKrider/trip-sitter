# Sample `/trip-check` Report: `examples/flawed_system_spec.md`

- **FINAL VERDICT**: `HALLUCINATING -- NO-GO`
- **KEY 1 STATUS (`scripts/grounding_check.py`)**: `NO-GO` (`5` deterministic findings)
- **KEY 2 STATUS (`trip-sitter` Blind Panel)**: `NO-GO` (`6` Blockers, `2` Major, `0` Nits)
- **DOC SHA-256**: `71c07fb725a3becda30e8db93ce7e69bc2ca25fde1af3cf8d3e235c591cbae56`
- **CHANNEL COVERAGE**: `5/5` Reported (`0` `NOT_RUN`)

---

## Executive Summary

- **Key 1 Deterministic Failure**: Five mechanical violations block approval before LLM review begins, including an unresolved owner stub, two nonexistent script paths, a 122-word prose wall, and a dual-packed numeric table cell.
- **Quantitative & Logic Breakdown**: Section 2 commits a `1,000x` millisecond-vs-second unit-scale break (`500ms + 30s = 530s`), blends 5m burst latency directly into 30d monthly SLA percentages, and accumulates billing money in binary floats.
- **Contradictions, Security & YAGNI**: Section 1 specifies a 5-minute batch job while Section 3 describes a continuous streaming worker, trusts client-supplied `tenant_id` headers directly, and proposes Kubernetes plus Kafka for 50 daily invoices with zero rollback plan.
- **Remediation Path**: Resolve all `BLOCKER` items, back SLA math with a deterministic query, enforce authenticated tenant resolution and immutable closed-month invoices, and re-run `/trip-check` before sealing `GROUNDING_LEDGER.md`.

---

## Channel Coverage

| Channel | Status | Blockers | Major | Nits |
| :--- | :---: | :---: | :---: | :---: |
| **KEY 1 (`grounding_check.py`)** | `NO-GO` | 5 | 0 | 0 |
| **QUANT (`trip-quant`)** | `NO-GO` | 2 | 1 | 0 |
| **PROOF (`trip-proof`)** | `NO-GO` | 2 | 0 | 0 |
| **DOCS (`trip-docs`)** | `NO-GO` | 1 | 0 | 0 |
| **OPS (`trip-ops`)** | `NO-GO` | 1 | 0 | 0 |
| **SYNC (`trip-sync`)** | `GO` | 0 | 1 | 0 |

---

## Key 1 Deterministic Findings (`scripts/grounding_check.py`)

```text
KEY 1: HALLUCINATION RISK / NO-GO
  doc_sha256: 71c07fb725a3becda30e8db93ce7e69bc2ca25fde1af3cf8d3e235c591cbae56
  [FAIL] STUB (line 7): Unresolved marker 'TBD' found.
  [FAIL] MISSING_PATH (line 9): Cited file path `pipelines/meter_billing_v2.py` does not exist on disk.
  [FAIL] PROSE_WALL (line 9): Paragraph has 122 words (cap: 120). Break into bold-lead-in takeaways or bullets.
  [FAIL] DUAL_PACKED_CELL (line 15, col 1): Multiple slash-packed numbers in cell '145ms / 99.95%'. Use one number per cell.
  [FAIL] MISSING_PATH (line 21): Cited file path `scripts/meter_billing_v2.py` does not exist on disk.
```

---

## Key 2 Severity-Ranked Findings

### BLOCKER

1. **`[QUANT]` `1,000x` Millisecond-vs-Second Unit-Scale Break (Section 2, Row 2)**: Adds `500ms` downstream timeout to `30s` gateway timeout and reports `530s` instead of `30.5s`. Normalize all durations to milliseconds before summing.
2. **`[QUANT]` Time-Window Conflation (Section 2, Row 1)**: Averages 5m burst p99 latency directly into a 30d monthly SLA availability percentage. Separate short-window latency metrics from monthly availability denominators.
3. **`[PROOF]` Unbacked Prompt-Side SLA Math & Nonexistent Scripts (Section 1 & Section 3, Items 1–2)**: Computes nonsense formula `100 - (145 / 300) = 99.52%` in prose while referencing nonexistent `"pipelines/meter_billing_v2.py"` and `"scripts/meter_billing_v2.py --verify"`. Back every metric with a verified script and unit test.
4. **`[PROOF]` Unlocked Concurrent Writes & Retroactive Invoice Mutation (Section 1 & Section 3, Item 4)**: Appends concurrently without locks or composite primary-key upserts and overwrites closed prior-month invoice rows in place. Enforce single-writer ownership, idempotent upserts, and append-only credit/debit adjustments for closed periods.
5. **`[DOCS]` Direct Internal Contradiction, Undefined Acronyms & Fluff (Section 1 vs. Section 3, Item 1)**: Section 1 specifies a 5-minute batch job whereas Section 3 describes a continuous streaming consumer; `Q-BILL` and `RDX-4` are never defined, and promotional adjectives (`seamless`, `robust`) replace concrete guarantees.
6. **`[OPS]` Trust-Boundary Auth Bypass, YAGNI Over-Engineering & Missing Rollback (Section 3, Items 3–4)**: Trusts client-supplied `tenant_id` headers directly (cross-tenant spoofing risk), proposes a 3-node Kubernetes cluster + Kafka for 50 daily invoices, leaves retry bounds undefined (`handle retries appropriately`), and omits a rollback runbook.

### MAJOR

7. **`[QUANT]` Binary Floating-Point Precision on Billing Totals (Section 2, Row 3)**: Accumulating sub-cent invoice charges in IEEE-754 floats introduces rounding drift. Store and sum integer minor units (cents/micro-dollars) or `Decimal`.
8. **`[SYNC]` Unpropagated Downstream Surface Changes (Section 3, Item 4)**: Introduces a new production billing pipeline while claiming zero CI or manifest updates are required. Register the pipeline schema, add CI validation, and update operational docs.
