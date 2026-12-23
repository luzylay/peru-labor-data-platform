-- Singular business-rule test: ensure all Gold KPI rates and incomes are within valid bounds.
with all_kpis as (
    select
        'mart_labor_kpis_region' as mart_name,
        informality_rate_pct,
        unemployment_rate_pct,
        avg_monthly_income_pen,
        weighted_pea_population
    from {{ ref('mart_labor_kpis_region') }}

    union all

    select
        'mart_labor_kpis_demographics' as mart_name,
        informality_rate_pct,
        unemployment_rate_pct,
        avg_monthly_income_pen,
        weighted_pea_population
    from {{ ref('mart_labor_kpis_demographics') }}

    union all

    select
        'mart_labor_kpis_age_group' as mart_name,
        informality_rate_pct,
        unemployment_rate_pct,
        avg_monthly_income_pen,
        weighted_pea_population
    from {{ ref('mart_labor_kpis_age_group') }}
)

select *
from all_kpis
where
    informality_rate_pct < 0
    or informality_rate_pct > 100
    or unemployment_rate_pct < 0
    or unemployment_rate_pct > 100
    or avg_monthly_income_pen < 0
    or weighted_pea_population < 0
