-- Singular business-rule test: ensure all Gold KPI rates and incomes are within valid bounds.
select
    survey_year,
    survey_quarter,
    region_name,
    informality_rate_pct,
    unemployment_rate_pct,
    avg_monthly_income_pen
from {{ ref('mart_labor_kpis_region') }}
where informality_rate_pct < 0
   or informality_rate_pct > 100
   or unemployment_rate_pct < 0
   or unemployment_rate_pct > 100
   or avg_monthly_income_pen < 0
