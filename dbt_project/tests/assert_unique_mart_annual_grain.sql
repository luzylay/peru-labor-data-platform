-- Singular grain test: (survey_year, region_name) must be unique in annual mart.
select
    survey_year,
    region_name,
    count(*) as duplicate_count
from {{ ref('mart_labor_kpis_annual') }}
group by 1, 2
having count(*) > 1
