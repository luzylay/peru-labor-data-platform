with source_data as (
    select * from {{ source('epen_bronze', 'epen_raw') }}
),

cleaned as (
    select
        cast(trim(record_id) as varchar) as record_id,
        cast(anio as integer) as survey_year,
        cast(trimestre as integer) as survey_quarter,
        cast(trim(departamento) as varchar) as region_name,
        cast(trim(area) as varchar) as area_type,
        upper(cast(trim(sexo) as varchar)) as gender_code,
        cast(edad as integer) as age_years,
        cast(trim(condicion_actividad) as varchar) as employment_status,
        cast(trim(formalidad) as varchar) as formality_status,
        cast(ingreso_mensual as double) as monthly_income_pen,
        cast(factor_expansion as double) as expansion_factor,
        -- Preserved cryptographic audit & lineage metadata
        cast(_ingestion_run_id as varchar) as _ingestion_run_id,
        cast(_ingested_at_utc as varchar) as _ingested_at_utc,
        cast(_source_file as varchar) as _source_file,
        cast(_source_sha256 as varchar) as _source_sha256
    from source_data
    where
        record_id is not null
        and cast(edad as integer) >= 14
        and cast(ingreso_mensual as double) >= 0
)

select * from cleaned
