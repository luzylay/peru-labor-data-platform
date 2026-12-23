-- Singular grain test: (survey_year, survey_quarter, age_group, gender_code) must be unique.
select
    survey_year,
    survey_quarter,
    age_group,
    gender_code,
    count(*) as duplicate_count
from {{ ref('mart_labor_kpis_age_group') }}
group by 1, 2, 3, 4
having count(*) > 1
