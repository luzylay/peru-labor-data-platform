# Business Analytics, KPI Tree, and Governance Framework

This document connects the technical architecture of `peru-labor-data-platform` with business decision-making frameworks: **KPI Trees**, the **5 V's of Big Data**, **Data Minimization & Bias Controls**, **SMART Hypotheses**, and **Executive Storytelling**.

## 1. Labor Market KPI Tree (INEI EPEN)

```mermaid
flowchart TD
    NS["North Star: Labor Market Health & Equity (Peru)"]
    NS --> B1["Branch 1: Employment Participation (PEA)"]
    NS --> B2["Branch 2: Labor Formality"]
    NS --> B3["Branch 3: Income & Pay Equity"]

    B1 --> M1["unemployment_rate_pct (Weighted)"]
    B1 --> M2["unemployment_qoq_pp (Quarter-over-Quarter Delta)"]

    B2 --> M3["informality_rate_pct (Weighted)"]
    B2 --> M4["informality_qoq_pp (Quarter-over-Quarter Delta)"]
    B2 --> M5["Youth vs Adult Gap (age_group: 14-24, 25-44, 45+)"]

    B3 --> M6["avg_monthly_income_pen (Weighted)"]
    B3 --> M7["Gender Pay Gap (gender_code: M vs F)"]
```

## 2. The 5 V's of Big Data Applied to This Platform

| Dimension | Platform Implementation |
| :--- | :--- |
| **Volume** | Columnar **Parquet** + **DuckDB / BigQuery** engine, scaling seamlessly from 20,609 records (2026 Q1-Q3) to hundreds of thousands across 47+ historical INEI EPEN quarters (2023-2026). |
| **Velocity** | Automated weekly scheduled orchestration via GitHub Actions (`scheduled-pipeline.yml`) and direct Parquet-to-BigQuery Sandbox loading (`ingestion/bq_loader.py`). |
| **Variety** | Official INEI adapter (`ingestion/inei_epen_adapter.py`) handling compressed `.zip` archives, `latin-1` CSVs, coded categorical dictionaries, and quarter-specific column names (`fa_efm26`, `fa_jja26`). |
| **Veracity** | SHA-256 file checksums, append-only JSONL audit logs, dbt enforced contracts (`contract: enforced: true`), 60+ automated data tests, `SQLFluff`, `pip-audit` (0 CVEs), and 100% adversarial SQL block rate. |
| **Value** | Actionable executive insights in **Google Data Studio** and governed natural-language querying over Gold marts. |

## 3. Data Minimization, Governance & Invisible Bias Controls

1. **Data Minimization (Privacy-by-Design):**
   - No personally identifiable information (PII) is ingested or exposed.
   - `record_id` is deterministically hashed (SHA-256) during Bronze ingestion.
   - BI tools and Text-to-SQL only access aggregated Gold marts (`epen_gold`), never individual survey rows.
2. **Controlling Invisible Statistical Biases in INEI EPEN:**
   - **Non-resident bias:** Filtered strictly to habitual residents (`RESIDENT == 1`) per official INEI methodology.
   - **Working-age bias:** Restricted strictly to valid working-age population (`14 <= age <= 98`, excluding missing code `99`).
   - **Unweighted sample bias:** All Gold rates and average incomes are weighted by the official quarterly expansion factor (`fa_*` -> `expansion_factor`) instead of naive unweighted counts.
   - **Rolling-quarter double-counting bias:** INEI Modulo 76 publishes monthly rolling quarters (`Ene-Feb-Mar`, `Feb-Mar-Abr`, etc.), where adjacent archives repeat 100% of overlapping months. Our adapter ingests strictly non-overlapping calendar quarters (`Q1: Ene-Feb-Mar`, `Q2: Abr-May-Jun`, `Q3: Jul-Ago-Set`, `Q4: Oct-Nov-Dic`) so every month is counted exactly once.
   - **Historical schema drift (`C312`):** Prior to Q4 2023, INEI Modulo 76 did not include the `C312` SUNAT tax-registration field. The multi-year series intentionally starts at **Q4 2023 through Q2 2026** (11 consecutive calendar quarters, 110,447 records) to prevent a false informality jump caused by missing schema columns.

## 4. SMART Business Hypotheses & Executive Storytelling

- **Hypothesis 1 (Unemployment Trend):** In Lima Metropolitana during 2026 (Q1 to Q3), weighted unemployment (`unemployment_rate_pct`) improved quarter-over-quarter (`unemployment_qoq_pp < 0`), dropping from **9.02% (Q1)** to **5.79% (Q3)**.
- **Hypothesis 2 (Gender Pay Gap):** Across all 2026 quarters in Lima Metropolitana, average monthly income for women (`F`) remains systematically lower than for men (`M`) by roughly **S/ 560 to S/ 675/month**, highlighting a structural equity lever.
- **Hypothesis 3 (Youth Vulnerability):** Young workers (`age_group = '14-24'`) experience higher informality and unemployment than prime-age adults (`25-44`), tracked explicitly in `mart_labor_kpis_age_group`.

## 5. SQL From Filter to Insight (4-Step Analytical Pattern)

All governed queries in `text_to_sql/` follow a 4-step structure:
1. **Filter (`WHERE`):** Define exact period (`survey_year`, `survey_quarter`) and segment (`region_name`, `age_group`, `gender_code`).
2. **Join (`JOIN`):** Combine only allowlisted Gold marts when cross-cutting metrics are needed.
3. **Aggregate (`SUM`, `AVG`, `LAG`):** Compute weighted KPIs and period-over-period deltas.
4. **Order & Limit (`ORDER BY`, `LIMIT`):** Present Top N executive rankings cleanly without information overload.
