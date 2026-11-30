<!-- TRIP-SITTER-SYNC
source_path: resources/standards/quantitative-spec.md
source_sha256: 7986b48ac10ee86e83ccd88fda7c9a1f90795a4431533dc4cb97989fc79baac9
github_blob_url: https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/quantitative-spec.md
github_raw_url: https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/quantitative-spec.md
sync_manifest_url: https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md
-->
> **GitHub Source**: [resources/standards/quantitative-spec.md](https://github.com/JimKrider/trip-sitter/blob/main/resources/standards/quantitative-spec.md) | **Raw**: [raw](https://raw.githubusercontent.com/JimKrider/trip-sitter/main/resources/standards/quantitative-spec.md) | **Source SHA-256**: `7986b48ac10ee86e` | **Sync Index**: [SYNC_MANIFEST.md](https://github.com/JimKrider/trip-sitter/blob/main/gemini-sync/SYNC_MANIFEST.md)

# Standard: Quantitative, Benchmark & Metric Specifications

Every quantitative model, billing pipeline, ML evaluation, performance benchmark, or analytics specification audited by Trip Sitter (`trip-quant` + `trip-proof`) must satisfy these invariants.

## 1. Deterministic Computation Boundary
- **Zero Prompt-Side Arithmetic**: Every derived ratio, percentile, rate, cost projection, or aggregate total must reference a concrete Python, SQL, or CLI computation script rather than ad-hoc prose math.
- **Primary Source & Vintage**: Every empirical metric must declare its upstream source, exact query/script, and explicit `As_Of_Date` or commit vintage.

## 2. Unit, Scale & Denominator Hygiene
- **Explicit Units Everywhere**: State exact units on every formula and table header (`ms`, `s`, `USD`, `bps`, `KiB` vs. `KB`, integer base units).
- **Scale Transition Normalization**: Explicitly normalize historical or cross-system unit-scale shifts in code rather than summing mixed scales.
- **Denominator Parity**: Numerator and denominator must share identical population scope, date window, and entity boundary; never double-count nested/derived components alongside direct totals.

## 3. Horizon Separation & Numeric Precision
- **Do Not Conflate Time Windows**: Keep short-horizon burst telemetry (e.g., 1m-5m spikes or intraday flows) separated from long-horizon aggregates (30d SLAs, monthly budgets, or quarterly totals).
- **Exact Precision for Money & High-Scale Integers**: Accumulate currency, billing ledgers, or high-decimal token units using integer minor/base units or `Decimal` — never binary IEEE-754 floating-point sums.
