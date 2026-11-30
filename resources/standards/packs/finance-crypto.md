# Optional Domain Pack: Finance, Regulatory & Crypto / On-Chain Systems

Attach this optional pack alongside [quantitative-spec.md](../quantitative-spec.md) when running `/trip-check` on financial models, regulatory filing pipelines, ETF/fund structures, or on-chain crypto telemetry.

## 1. Regulatory & Financial Modeling Invariants
- **Filing Unit-Scale Breaks**: Normalize known reporting-scale transitions (such as `$1,000` vs. `$1` SEC filing regime changes) explicitly in ingestion code before summing historical series.
- **Look-Through & Double-Counting**: Separate direct holdings from Fund-of-Funds or ETF constituent pass-through sleeves (`ALLOCATES_TO_FUND` / `HOLDS_CONSTITUENT`) so underlying exposure is never counted twice.
- **Fee & Yield Separation**: Distinguish gross stated expense ratios from active fee-waiver schedules with explicit expiration dates.
- **Identifier Preservation**: Persist leading-zero regulatory and security identifiers (`CIK`, `CUSIP`, `ISIN`, `LEI`) strictly as `TEXT` strings, never comma-formatted numbers.

## 2. Crypto & On-Chain Telemetry Invariants
- **Base-Unit Precision**: Store and reconcile `10^8` / `10^18` token supplies using exact integer base units or `Decimal`.
- **Cohort vs. Exchange Flow Separation**: UTXO or holder-age cohort shifts reflect coin aging and band migration, not exchange inflows or withdrawals; never subtract mining issuance from cohort deltas.
- **Custody & Wallet-Rail Distortions**: Label qualified custodian boundaries explicitly and flag venue deposit/withdrawal maintenance freezes before interpreting price or spread dislocations as organic demand.
- **Point-in-Time Reserve Vintages**: Tag every exchange, corporate, or sovereign reserve snapshot with its exact block height or `As_Of_Date`.
