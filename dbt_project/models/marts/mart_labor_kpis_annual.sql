with enriched as (
    select * from {{ ref('int_epen_pea_enriched') }}
),

macro_context as (
    select * from {{ ref('peru_macro_context') }}
),

annual_agg as (
    select
        cast(survey_year as {{ type_bigint() }}) as survey_year,
        cast(region_name as {{ type_string() }}) as region_name,
        cast(count(distinct survey_quarter) as {{ type_bigint() }}) as quarters_covered,
        cast(count(*) as {{ type_bigint() }}) as sample_records,
        cast(
            round(sum(is_pea * expansion_factor) / nullif(count(distinct survey_quarter), 0), 2)
            as numeric
        ) as avg_quarterly_pea_population,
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
    group by 1, 2
),

with_yoy as (
    select
        a.survey_year,
        a.region_name,
        a.quarters_covered,
        a.sample_records,
        a.avg_quarterly_pea_population,
        a.informality_rate_pct,
        a.unemployment_rate_pct,
        a.avg_monthly_income_pen,
        cast(
            round(
                a.informality_rate_pct - lag(a.informality_rate_pct) over (
                    partition by a.region_name
                    order by a.survey_year
                ),
                2
            )
            as numeric
        ) as informality_yoy_pp,
        cast(
            round(
                a.unemployment_rate_pct - lag(a.unemployment_rate_pct) over (
                    partition by a.region_name
                    order by a.survey_year
                ),
                2
            )
            as numeric
        ) as unemployment_yoy_pp,
        cast(
            round(
                100.0 * (
                    a.avg_monthly_income_pen - lag(a.avg_monthly_income_pen) over (
                        partition by a.region_name
                        order by a.survey_year
                    )
                ) / nullif(
                    lag(a.avg_monthly_income_pen) over (
                        partition by a.region_name
                        order by a.survey_year
                    ),
                    0
                ),
                2
            )
            as numeric
        ) as income_yoy_pct,
        cast(coalesce(m.macro_phase, 'Unclassified') as {{ type_string() }}) as macro_phase,
        cast(
            coalesce(m.economic_context, 'No macroeconomic annotation available.')
            as {{ type_string() }}
        ) as economic_context,
        a.latest_ingested_at_utc
    from annual_agg as a
    left join macro_context as m
        on a.survey_year = cast(m.survey_year as {{ type_bigint() }})
)

select * from with_yoy
