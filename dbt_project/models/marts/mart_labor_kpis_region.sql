with enriched as (
    select * from {{ ref('int_epen_pea_enriched') }}
),

aggregated as (
    select
        cast(survey_year as {{ type_bigint() }}) as survey_year,
        cast(survey_quarter as {{ type_bigint() }}) as survey_quarter,
        cast(region_name as {{ type_string() }}) as region_name,
        cast(count(*) as {{ type_bigint() }}) as sample_records,
        cast(sum(is_employed) as {{ type_bigint() }}) as employed_records,
        cast(sum(is_unemployed) as {{ type_bigint() }}) as unemployed_records,
        cast(
            round(sum(is_pea * expansion_factor), 2)
            as numeric
        ) as weighted_pea_population,
        cast(
            round(
                100.0 * sum(is_informal * expansion_factor)
                / nullif(sum(is_employed * expansion_factor), 0),
                2
            )
            as numeric
        ) as informality_rate_pct,
        cast(
            round(
                100.0 * sum(is_unemployed * expansion_factor)
                / nullif(sum(is_pea * expansion_factor), 0),
                2
            )
            as numeric
        ) as unemployment_rate_pct,
        cast(
            round(
                sum(weighted_income_pen)
                / nullif(sum(is_employed * expansion_factor), 0),
                2
            )
            as numeric
        ) as avg_monthly_income_pen,
        cast(max(_ingested_at_utc) as {{ type_string() }}) as latest_ingested_at_utc
    from enriched
    group by 1, 2, 3
),

with_qoq as (
    select
        survey_year,
        survey_quarter,
        region_name,
        sample_records,
        employed_records,
        unemployed_records,
        weighted_pea_population,
        informality_rate_pct,
        unemployment_rate_pct,
        avg_monthly_income_pen,
        cast(
            round(
                informality_rate_pct - lag(informality_rate_pct) over (
                    partition by region_name
                    order by survey_year, survey_quarter
                ),
                2
            )
            as numeric
        ) as informality_qoq_pp,
        cast(
            round(
                unemployment_rate_pct - lag(unemployment_rate_pct) over (
                    partition by region_name
                    order by survey_year, survey_quarter
                ),
                2
            )
            as numeric
        ) as unemployment_qoq_pp,
        latest_ingested_at_utc
    from aggregated
)

select * from with_qoq
