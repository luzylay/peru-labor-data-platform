-- Singular grain test: (survey_year, survey_quarter, gender_code, area_type) must be unique.
select
    survey_year,
    survey_quarter,
    gender_code,
    area_type,
    count(*) as duplicate_count
from {{ ref('mart_labor_kpis_demographics') }}
group by 1, 2, 3, 4
having count(*) > 1
