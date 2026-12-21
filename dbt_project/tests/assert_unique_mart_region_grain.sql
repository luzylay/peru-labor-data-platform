-- Singular grain test: (survey_year, survey_quarter, region_name) must be unique.
select
    survey_year,
    survey_quarter,
    region_name,
    count(*) as duplicate_count
from {{ ref('mart_labor_kpis_region') }}
group by 1, 2, 3
having count(*) > 1
