with enriched as (
    select * from {{ ref('int_epen_pea_enriched') }}
),

aggregated as (
    select
        cast(survey_year as integer) as survey_year,
        cast(survey_quarter as integer) as survey_quarter,
        cast(gender_code as varchar) as gender_code,
        cast(area_type as varchar) as area_type,
        cast(count(*) as bigint) as sample_records,
        cast(
            round(sum(is_pea * expansion_factor), 2)
            as double
        ) as weighted_pea_population,
        cast(
            round(
                100.0 * sum(is_informal * expansion_factor)
                / nullif(sum(is_employed * expansion_factor), 0),
                2
            )
            as double
        ) as informality_rate_pct,
        cast(
            round(
                100.0 * sum(is_unemployed * expansion_factor)
                / nullif(sum(is_pea * expansion_factor), 0),
                2
            )
            as double
        ) as unemployment_rate_pct,
        cast(
            round(
                sum(weighted_income_pen)
                / nullif(sum(is_employed * expansion_factor), 0),
                2
            )
            as double
        ) as avg_monthly_income_pen,
        cast(max(_ingested_at_utc) as varchar) as latest_ingested_at_utc
    from enriched
    group by 1, 2, 3, 4
)

select * from aggregated
