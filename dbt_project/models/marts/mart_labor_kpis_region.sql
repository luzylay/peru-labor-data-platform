with silver as (
    select * from {{ ref('stg_epen_empleo') }}
),

aggregated as (
    select
        cast(survey_year as integer) as survey_year,
        cast(survey_quarter as integer) as survey_quarter,
        cast(region_name as varchar) as region_name,
        cast(count(*) as bigint) as sample_records,
        cast(
            sum(case when employment_status = 'Ocupado' then 1 else 0 end)
            as bigint
        ) as employed_records,
        cast(
            sum(case when employment_status = 'Desocupado' then 1 else 0 end)
            as bigint
        ) as unemployed_records,
        cast(
            round(
                100.0 * sum(
                    case
                        when employment_status = 'Ocupado' and formality_status = 'Informal'
                        then 1 else 0
                    end
                ) / nullif(sum(case when employment_status = 'Ocupado' then 1 else 0 end), 0),
                2
            )
            as double
        ) as informality_rate_pct,
        cast(
            round(
                100.0 * sum(case when employment_status = 'Desocupado' then 1 else 0 end)
                / nullif(
                    sum(case when employment_status in ('Ocupado', 'Desocupado') then 1 else 0 end),
                    0
                ),
                2
            )
            as double
        ) as unemployment_rate_pct,
        cast(
            round(
                avg(case when employment_status = 'Ocupado' then monthly_income_pen end),
                2
            )
            as double
        ) as avg_monthly_income_pen,
        cast(max(_ingested_at_utc) as varchar) as latest_ingested_at_utc
    from silver
    group by 1, 2, 3
)

select * from aggregated
