with silver as (
    select * from {{ ref('stg_epen_empleo') }}
),

enriched as (
    select
        record_id,
        survey_year,
        survey_quarter,
        region_name,
        area_type,
        gender_code,
        age_years,
        case
            when age_years between 14 and 24 then '14-24'
            when age_years between 25 and 44 then '25-44'
            else '45+'
        end as age_group,
        employment_status,
        formality_status,
        monthly_income_pen,
        expansion_factor,
        case
            when employment_status in ('Ocupado', 'Desocupado') then 1
            else 0
        end as is_pea,
        case
            when employment_status = 'Ocupado' then 1
            else 0
        end as is_employed,
        case
            when employment_status = 'Desocupado' then 1
            else 0
        end as is_unemployed,
        case
            when employment_status = 'Ocupado' and formality_status = 'Informal' then 1
            else 0
        end as is_informal,
        case
            when employment_status = 'Ocupado' then monthly_income_pen * expansion_factor
            else 0.0
        end as weighted_income_pen,
        _ingestion_run_id,
        _ingested_at_utc,
        _source_file,
        _source_sha256
    from silver
)

select * from enriched
