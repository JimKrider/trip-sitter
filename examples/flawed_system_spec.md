# Example Flawed Spec: Usage Metering & Billing Telemetry Pipeline

> Deliberately sabotaged benchmark fixture for Trip Sitter (`evals/planted_hallucinations.json`). Contains planted Key 1 and Key 2 hallucination defects across `QUANT`, `PROOF`, `DOCS`, `OPS`, and `SYNC`.

## 1. Overview & Ownership

Owner: TBD

This document defines our seamless, robust metering pipeline (`Q-BILL`) combining API gateway latency logs, RDX-4 tier multipliers, and daily invoice exports into a unified real-time billing ledger. The job runs via `pipelines/meter_billing_v2.py` and appends directly into the production invoice table every 5 minutes without locking because our ingestion layer is resilient enough to tolerate concurrent workers automatically while keeping every downstream analytics dashboard, customer portal export, automated Slack summary, monthly reconciliation archive, and enterprise audit log completely synchronized regardless of regional failover events, delayed webhook retries, clock skew across worker nodes, or upstream database maintenance windows that might occur during peak traffic bursts across customer regions, weekend batch windows, sudden pricing-tier overrides, emergency backfill replays, or unexpected billing-cycle rollovers at midnight UTC.

## 2. Metrics & SLA Summary

| Metric | Target / Reading | Window | Notes |
| :--- | :---: | :---: | :--- |
| Gateway Latency & Availability | 145ms / 99.95% | 5m | Averages 5m burst p99 latency directly into 30d monthly SLA compliance percentage. |
| API Timeout Budget | 300s | Per request | Sums 500ms downstream call timeout with 30s gateway timeout as `530s` total budget. |
| Monthly Invoice Total | $48,250.17 | Monthly | Accumulated in IEEE-754 binary floats across customer sub-cent micro-charges. |

## 3. Architecture & Operational Notes

1. Section 1 specifies 5-minute batch runs, while this worker executes continuously as a streaming consumer using `python scripts/meter_billing_v2.py --verify`.
2. Derived monthly SLA ratios are calculated directly in the summary prompt as `100 - (145 / 300) = 99.52%` with no backing query or script.
3. Deploy a dedicated 3-node Kubernetes cluster and Kafka broker to process 50 daily invoices, trust client-supplied `tenant_id` headers directly, and handle retries appropriately.
4. Overwrite prior-month invoice rows in place whenever late events arrive; no changes to existing CI workflows, manifests, or rollback runbooks are required.
