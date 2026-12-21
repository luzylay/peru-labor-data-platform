with source_data as (
    select * from {{ source('epen_bronze', 'epen_raw') }}
),

cleaned as (
    select
        cast(trim(record_id) as {{ type_string() }}) as record_id,
        cast(anio as {{ type_int() }}) as survey_year,
        cast(trimestre as {{ type_int() }}) as survey_quarter,
        cast(trim(departamento) as {{ type_string() }}) as region_name,
        cast(trim(area) as {{ type_string() }}) as area_type,
        upper(cast(trim(sexo) as {{ type_string() }})) as gender_code,
        cast(edad as {{ type_int() }}) as age_years,
        cast(trim(condicion_actividad) as {{ type_string() }}) as employment_status,
        cast(trim(formalidad) as {{ type_string() }}) as formality_status,
        cast(ingreso_mensual as {{ type_float() }}) as monthly_income_pen,
        cast(factor_expansion as {{ type_float() }}) as expansion_factor,
        -- Preserved cryptographic audit & lineage metadata
        cast(_ingestion_run_id as {{ type_string() }}) as _ingestion_run_id,
        cast(_ingested_at_utc as {{ type_string() }}) as _ingested_at_utc,
        cast(_source_file as {{ type_string() }}) as _source_file,
        cast(_source_sha256 as {{ type_string() }}) as _source_sha256
    from source_data
    where
        record_id is not null
        and cast(edad as {{ type_int() }}) >= 14
        and cast(ingreso_mensual as {{ type_float() }}) >= 0
)

select * from cleaned
