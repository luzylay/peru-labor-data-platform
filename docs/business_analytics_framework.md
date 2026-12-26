# Business Analytics, Governance & Executive Storytelling Framework

This document connects the technical architecture of `peru-labor-data-platform` with structured business analytics and governance disciplines: the **4 Levels of Analytics Maturity**, **KPI Trees**, the **5 V's of Big Data**, **RACI Governance**, **Data Minimization & Bias Controls**, a **6-Slide Executive Storytelling Script**, **SMART Hypotheses**, and an **MLOps Operational Checklist**.

![Peru Labor Insights 2023 to 2026](assets/labor_insights_2023_2026.png)

*Reproducible visual asset generated directly from read-only Gold marts (`mart_labor_kpis_annual` and `mart_labor_kpis_age_group`) via [analytics/generate_insights_chart.py](../analytics/generate_insights_chart.py) with SHA-256 audit logging.*

---

## 1. Analytics Maturity Ladder (Where This Platform Stands)

| Level | Core Question | Current Status | Platform Implementation |
| :--- | :--- | :--- | :--- |
| **1. Descriptive** | *What happened?* | **Live (100%)** | `mart_labor_kpis_annual`, `mart_labor_kpis_region`, and Google Data Studio tracking 110,447 official INEI records (Q4 2023 to Q2 2026). |
| **2. Diagnostic** | *Why did it happen and where are the gaps?* | **Live (100%)** | `mart_labor_kpis_demographics`, `mart_labor_kpis_age_group`, QoQ/YoY window deltas, and `peru_macro_context` exposing youth (`14-24`) and female (`45+`) gaps. |
| **3. Predictive** | *What is likely to happen next?* | **Live (100%)** | `analytics/labor_ml.py`: temporal Out-of-Time LogisticRegression (Train 2023-2025 vs Test 2026, weighted by `expansion_factor`, **ROC-AUC 0.7484**, zero `.pkl` files). |
| **4. Prescriptive** | *Which action maximizes social/business impact?* | **Live (100%)** | `analytics/prescriptive_simulator.py`: Gold-only What-If simulator quantifying formalization impact across cohorts (Q2 2026 top levers: `45+ M` -1.35 pp, `45+ F` -1.27 pp). |

---

## 2. Labor Market KPI Tree (INEI EPEN)

```mermaid
flowchart TD
    NS["North Star: Labor Market Health & Equity (Peru)"]
    NS --> B1["Branch 1: Employment Participation (PEA)"]
    NS --> B2["Branch 2: Labor Formality"]
    NS --> B3["Branch 3: Income & Pay Equity"]

    B1 --> M1["unemployment_rate_pct (Weighted)"]
    B1 --> M2["unemployment_qoq_pp & unemployment_yoy_pp"]

    B2 --> M3["informality_rate_pct (Weighted)"]
    B2 --> M4["informality_qoq_pp & informality_yoy_pp"]
    B2 --> M5["Age Vulnerability (14-24, 25-44, 45+)"]

    B3 --> M6["avg_monthly_income_pen & income_yoy_pct"]
    B3 --> M7["Gender Pay Gap (gender_code: M vs F)"]
```

---

## 3. The 5 V's of Big Data Applied to This Platform

| Dimension | Platform Implementation |
| :--- | :--- |
| **Volume** | Columnar **Parquet** + **DuckDB / BigQuery** engine scaling cleanly across 110,447 non-overlapping INEI records (Q4 2023 to Q2 2026) with zero billing on BigQuery Sandbox. |
| **Velocity** | Automated weekly scheduled orchestration via GitHub Actions (`scheduled-pipeline.yml`) and direct Parquet-to-BigQuery Sandbox loading (`ingestion/bq_loader.py`). |
| **Variety** | Official INEI adapter (`ingestion/inei_epen_adapter.py`) handling compressed `.zip` archives, `latin-1` CSVs, coded categorical dictionaries, and quarter-specific expansion factors (`fa_ond23` through `fa_amj26`). |
| **Veracity** | SHA-256 file checksums, append-only JSONL audit logs, dbt enforced contracts (`contract: enforced: true`), **73 automated dbt checks**, `SQLFluff`, `pip-audit` (0 CVEs), and 100% adversarial SQL block rate. |
| **Value** | Decision-ready executive insights in **Google Data Studio** and governed read-only querying over Gold marts. |

---

## 4. Roles, Governance & RACI Matrix

Clear ownership prevents broken pipelines, silent schema drift, and unauthorized data access:

| Activity | Data Engineer | Analytics Engineer (dbt) | Policy / Business Analyst | Security & Governance Lead |
| :--- | :---: | :---: | :---: | :---: |
| INEI ZIP/CSV ingestion & SHA-256 audit (`Bronze`) | **R / A** | C | I | C |
| Silver/Gold dbt modeling, contracts & 73 checks | C | **R / A** | C | I |
| KPI definitions, macro context & executive insights | I | C | **R / A** | I |
| CI security gates (`pip-audit`, Bandit, SQL guardrails) | R | C | I | **A** |
| Text-to-SQL allowlist updates & audit log review | C | R | C | **A** |

*(**R** = Responsible, **A** = Accountable, **C** = Consulted, **I** = Informed)*

---

## 5. Data Minimization & Invisible Bias Controls

1. **Data Minimization (Privacy-by-Design):**
   - Zero personally identifiable information (PII) is ingested or stored.
   - `record_id` is deterministically hashed (SHA-256) during Bronze ingestion.
   - Google Data Studio and Text-to-SQL only access aggregated Gold marts (`epen_gold`), never individual survey rows.
2. **Controlling Invisible Statistical Biases in INEI EPEN:**
   - **Non-resident bias:** Strictly filtered to habitual residents (`RESIDENT == 1`) per official INEI methodology.
   - **Working-age bias:** Strictly restricted to valid working-age population (`14 <= age <= 98`, excluding missing code `99`).
   - **Unweighted sample bias:** All Gold rates and average incomes are weighted by the official quarterly expansion factor (`fa_*` -> `expansion_factor`).
   - **Rolling-quarter double-counting bias:** INEI Módulo 76 publishes monthly rolling quarters (`Ene-Feb-Mar`, `Feb-Mar-Abr`, etc.) where adjacent archives repeat 100% of overlapping months (verified directly: 9,268 identical person-month rows repeated between Q1 and Feb-Mar-Abr 2026). Our pipeline ingests strictly non-overlapping calendar quarters (`Q1`, `Q2`, `Q3`, `Q4`) so every month is counted exactly once.
   - **Historical schema drift (`C312`):** Prior to Q4 2023, INEI Módulo 76 did not include the `C312` SUNAT tax-registration field. The multi-year series intentionally starts at **Q4 2023 through Q2 2026** (11 consecutive calendar quarters, 110,447 records) to prevent an artificial informality distortion caused by missing schema columns.

---

## 6. Executive Storytelling Script (6-Slide Narrative)

Structured for decision-makers using verified 2023 to 2026 INEI EPEN data (`Lima Metropolitana`):

| Slide | Guiding Question | Verified Evidence & Narrative |
| :--- | :--- | :--- |
| **Slide 1** | **What is happening?** | Between Q4 2023 and Q2 2026, urban labor indicators in Lima Metropolitana recovered steadily: weighted informality fell from **38.93% to 36.45%** while average monthly income rose from **S/ 1,945 to S/ 2,303**. |
| **Slide 2** | **Why does it matter?** | Aggregate recovery hides deep structural vulnerabilities: over one-third of occupied workers remain informal, limiting pension coverage, tax formalization, and household financial resilience. |
| **Slide 3** | **Which data confirm it?** | 110,447 non-overlapping INEI EPEN records across 11 calendar quarters (Q4 2023 to Q2 2026), weighted with official `fa_*` factors and validated by **73/73 dbt tests** and SHA-256 lineage. |
| **Slide 4** | **Which segments or patterns stand out?** | Three structural patterns persist: (1) **Youth (`14-24`)** face **10.1% to 11.3%** unemployment in Q2 2026 (3x higher than adults `25-44` at 3.1% to 5.9%); (2) **Women `45+`** face **47.0%** informality vs **39.0%** for men `45+`; (3) **Gender pay gap** exceeds **S/ 600 to S/ 700/month** among adults and `45+`. |
| **Slide 5** | **What actions do we propose?** | Focus public and corporate initiatives on two high-leverage segments instead of generic programs: (a) **Youth employability & first-job formal placement (`14-24`)**, and (b) **Targeted formalization and upskilling for women `45+`**. |
| **Slide 6** | **How will we measure impact?** | Track quarterly `unemployment_qoq_pp`, `informality_qoq_pp`, and `income_yoy_pct` in `epen_gold` via Google Data Studio and automated dbt/CI runs each quarter. |

---

## 7. SMART Business Hypotheses & 4-Step SQL Pattern

### SMART Hypotheses
- **H1 (Macro Recovery):** Between 2024 and 2025 (full 4-quarter baselines), weighted average monthly income in Lima Metropolitana increased by more than 5% YoY (`+9.31%` verified: S/ 2,045.65 to S/ 2,236.02) while unemployment dropped (`-0.81 pp`).
- **H2 (Youth Unemployment Gap):** Across 2026 calendar quarters, workers aged `14-24` exhibit at least 2x the unemployment rate of prime-age adults (`25-44`), confirmed in `mart_labor_kpis_age_group`.
- **H3 (Older Female Informality):** Women aged `45+` exhibit systematically higher informality than men aged `45+` (`46.96%` vs `39.03%` in Q2 2026).

### Analytical SQL Pattern (Filter -> Join -> Aggregate -> Order/Limit)
All governed queries in `text_to_sql/` follow this 4-step structure:
1. **Filter (`WHERE`):** Scope exact period (`survey_year`, `survey_quarter`) and segment (`region_name`, `age_group`, `gender_code`).
2. **Join (`JOIN`):** Combine only allowlisted Gold marts (`epen_gold`) when cross-cutting context is needed.
3. **Aggregate (`SUM`, `AVG`, `LAG`):** Compute weighted KPIs and QoQ/YoY deltas.
4. **Order & Limit (`ORDER BY`, `LIMIT`):** Present Top N executive rankings cleanly (enforced by `max_rows` in `text_to_sql/executor.py`).

---

## 8. Predictive ML Framing & MLOps Operational Checklist

Implemented in `analytics/labor_ml.py` (**Level 3: Predictive**, temporal Out-of-Time split 2023-2025 Train vs 2026 Test, weighted LogisticRegression, ROC-AUC **0.7484**, zero `.pkl` files) and `analytics/prescriptive_simulator.py` (**Level 4: Prescriptive**, Gold-only What-If simulator):

### Supervised Model Framing
- **Problem type:** Supervised binary classification predicting **individual informality risk** (`Informal = 1` vs `Formal = 0`), justified because official INEI labels (`C311`/`C312`) are available across all 110,447 historical records.
- **Primary evaluation metric:** Prioritize **Recall** (minimizing missed vulnerable informal workers in policy targeting) balanced with **Precision / F1-score** (avoiding misallocated public budgets), rather than raw `Accuracy`.
- **Prescriptive link:** Rank high-risk cohorts to simulate how targeted formalization reduces overall Lima Metropolitana informality.

### Minimum MLOps Operational Checklist

| Operational Pillar | Standard Defined for This Platform |
| :--- | :--- |
| **3 Core Monitoring Metrics** | (1) **Input Data Drift** (age, gender, and expansion factor distribution shifts); (2) **Model Performance Decay** (quarterly Recall/F1 on newly released INEI quarters); (3) **Pipeline Integrity** (73/73 dbt checks + 0 CVEs via `pip-audit`). |
| **Update Frequency** | **Quarterly** (aligned with each new non-overlapping INEI EPEN calendar quarter release), plus weekly automated CI verification (`scheduled-pipeline.yml`). |
| **Failure & Rollback Protocol** | Any failed dbt contract, schema drift (e.g., missing `C312`), CVE detection, or eval regression blocks deployment in GitHub Actions; previous verified Gold tables remain intact and audit logs (`JSONL`) preserve the failed run trace. |
| **Notification & Escalation** | Alert **Data Engineering** (ingestion/schema failures), **Analytics Engineering** (dbt contract/test failures), and **Security & Governance** (`pip-audit` CVEs or SQL guardrail `DENY` spikes). |
