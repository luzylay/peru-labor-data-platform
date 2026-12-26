"""Auditable generator for docs/assets/labor_insights_2023_2026.png from Gold marts."""

import json
from dataclasses import asdict, dataclass
from pathlib import Path
from uuid import uuid4

import duckdb
import pandas as pd

from ingestion.audit import compute_file_sha256, utc_now_iso
from ingestion.config import get_settings

ANNUAL_QUERY = """
SELECT
    survey_year,
    quarters_covered,
    sample_records,
    informality_rate_pct,
    unemployment_rate_pct,
    avg_monthly_income_pen
FROM mart_labor_kpis_annual
WHERE region_name = ?
ORDER BY survey_year
"""

LATEST_AGE_GROUP_QUERY = """
WITH latest_period AS (
    SELECT survey_year, survey_quarter
    FROM mart_labor_kpis_age_group
    ORDER BY survey_year DESC, survey_quarter DESC
    LIMIT 1
)
SELECT
    a.survey_year,
    a.survey_quarter,
    a.age_group,
    a.gender_code,
    a.sample_records,
    a.informality_rate_pct,
    a.unemployment_rate_pct,
    a.avg_monthly_income_pen
FROM mart_labor_kpis_age_group AS a
INNER JOIN latest_period AS p
    ON a.survey_year = p.survey_year
   AND a.survey_quarter = p.survey_quarter
ORDER BY a.age_group, a.gender_code
"""


@dataclass(frozen=True)
class ChartAuditEvent:
    """Immutable audit record for a reproducible visual asset build."""

    run_id: str
    timestamp_utc: str
    source_database: str
    source_tables: list[str]
    output_image: str
    output_sha256: str
    total_records_represented: int
    latest_period: str


def fetch_chart_datasets(
    duckdb_path: Path,
    region_name: str = "Lima Metropolitana",
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Read Gold KPI datasets in sandboxed read-only DuckDB mode (zero external access)."""
    if not duckdb_path.is_file():
        raise FileNotFoundError(f"DuckDB database not found: {duckdb_path}")

    with duckdb.connect(
        str(duckdb_path),
        read_only=True,
        config={"enable_external_access": False},
    ) as conn:
        annual_df = conn.execute(ANNUAL_QUERY, [region_name]).fetchdf()
        age_df = conn.execute(LATEST_AGE_GROUP_QUERY).fetchdf()

    if annual_df.empty or age_df.empty:
        raise ValueError("Gold tables returned empty datasets; run dbt build first.")
    return annual_df, age_df


def _quarter_label(quarters_covered: int, year: int, is_first: bool, is_last: bool) -> str:
    if quarters_covered == 4:
        return f"{year}\n(Q1-Q4)"
    if is_first:
        return f"{year}\n(Q{5 - quarters_covered})"
    if is_last:
        return f"{year}\n(Q1-Q{quarters_covered})"
    return f"{year}\n({quarters_covered}Q)"


def render_labor_insights_chart(
    annual_df: pd.DataFrame,
    age_df: pd.DataFrame,
    output_path: Path,
) -> Path:
    """Render the two-panel executive chart directly from Gold DataFrames."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np

    plt.rcParams["font.sans-serif"] = "DejaVu Sans"
    plt.rcParams["axes.edgecolor"] = "#CCCCCC"
    plt.rcParams["axes.linewidth"] = 0.8

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=180)
    fig.patch.set_facecolor("white")

    # Panel 1: Descriptive Annual Macro Evolution
    total_records = int(annual_df["sample_records"].sum())
    min_year = int(annual_df["survey_year"].min())
    max_year = int(annual_df["survey_year"].max())
    years_labels = [
        _quarter_label(
            int(row["quarters_covered"]),
            int(row["survey_year"]),
            idx == 0,
            idx == len(annual_df) - 1,
        )
        for idx, (_, row) in enumerate(annual_df.iterrows())
    ]
    income = annual_df["avg_monthly_income_pen"].astype(float).tolist()
    informality = annual_df["informality_rate_pct"].astype(float).tolist()
    x = np.arange(len(years_labels))

    bars = ax1.bar(
        x, income, width=0.52, color="#D97746", alpha=0.9, label="Ingreso Promedio (S/)"
    )
    ax1.set_ylim(0, max(income) * 1.38)
    ax1.set_ylabel(
        "Ingreso Mensual Promedio (PEN)", color="#8C3B19", fontsize=10, fontweight="bold"
    )
    ax1.set_xticks(x)
    ax1.set_xticklabels(years_labels, fontsize=9.5)
    ax1.grid(axis="y", linestyle="--", alpha=0.35)
    ax1.set_title(
        f"1. Analítica Descriptiva: Evolución {min_year} a {max_year}\n"
        f"(Lima Metropolitana, {total_records:,} registros INEI)",
        fontsize=11,
        fontweight="bold",
        color="#222222",
        pad=12,
    )
    for bar, val in zip(bars, income, strict=True):
        ax1.text(
            bar.get_x() + bar.get_width() / 2,
            val * 0.52,
            f"S/ {val:,.0f}",
            ha="center",
            va="center",
            fontsize=9.5,
            fontweight="bold",
            color="white",
        )

    ax1_r = ax1.twinx()
    ax1_r.plot(
        x,
        informality,
        color="#9B1B1B",
        marker="o",
        linewidth=2.6,
        markersize=7,
        label="Informalidad (%)",
    )
    ax1_r.set_ylim(24, max(informality) + 3.5)
    ax1_r.set_ylabel("Tasa de Informalidad (%)", color="#9B1B1B", fontsize=10, fontweight="bold")
    for xi, yi in zip(x, informality, strict=True):
        ax1_r.text(
            xi, yi + 0.6, f"{yi:.2f}%", ha="center", va="bottom",
            fontsize=9, fontweight="bold", color="#9B1B1B",
        )

    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax1_r.get_legend_handles_labels()
    ax1.legend(
        lines1 + lines2, labels1 + labels2, loc="lower right",
        frameon=True, facecolor="white", framealpha=0.95, fontsize=8.5,
    )

    # Panel 2: Diagnostic Age & Gender Gap (Latest Available Quarter)
    latest_y = int(age_df["survey_year"].iloc[0])
    latest_q = int(age_df["survey_quarter"].iloc[0])
    ordered_groups = ["14-24", "25-44", "45+"]
    group_labels = ["14-24\n(Jóvenes)", "25-44\n(Adultos)", "45+\n(Mayores)"]

    pivot_inc = age_df.pivot(
        index="age_group", columns="gender_code", values="avg_monthly_income_pen"
    ).astype(float)
    pivot_unemp = age_df.pivot(
        index="age_group", columns="gender_code", values="unemployment_rate_pct"
    ).astype(float)
    pivot_inf = age_df.pivot(
        index="age_group", columns="gender_code", values="informality_rate_pct"
    ).astype(float)

    missing_groups = [g for g in ordered_groups if g not in pivot_inc.index]
    missing_genders = [g for g in ("M", "F") if g not in pivot_inc.columns]
    if missing_groups or missing_genders:
        raise ValueError(
            f"Incomplete age/gender matrix in Gold data: "
            f"missing_groups={missing_groups}, missing_genders={missing_genders}"
        )

    inc_m = [float(pivot_inc.loc[g, "M"]) for g in ordered_groups]
    inc_f = [float(pivot_inc.loc[g, "F"]) for g in ordered_groups]
    x2 = np.arange(len(ordered_groups))
    w = 0.34

    b_m = ax2.bar(x2 - w / 2, inc_m, width=w, color="#9B1B1B", label="Hombres (M)")
    b_f = ax2.bar(x2 + w / 2, inc_f, width=w, color="#E08E6D", label="Mujeres (F)")
    ax2.set_ylim(0, max(inc_m + inc_f) * 1.26)
    ax2.set_ylabel(
        "Ingreso Mensual Promedio (PEN)", color="#222222", fontsize=10, fontweight="bold"
    )
    ax2.set_xticks(x2)
    ax2.set_xticklabels(group_labels, fontsize=9.5)
    ax2.grid(axis="y", linestyle="--", alpha=0.35)
    ax2.set_title(
        f"2. Analítica Diagnóstica: Brecha por Edad y Género\n"
        f"(Q{latest_q} {latest_y}, Datos Ponderados INEI EPEN)",
        fontsize=11,
        fontweight="bold",
        color="#222222",
        pad=12,
    )

    for bar, val in zip(b_m, inc_m, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2, val + 55, f"S/ {val:,.0f}",
            ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#7A1414",
        )
    for bar, val in zip(b_f, inc_f, strict=True):
        ax2.text(
            bar.get_x() + bar.get_width() / 2, val + 55, f"S/ {val:,.0f}",
            ha="center", va="bottom", fontsize=8.5, fontweight="bold", color="#8C3B19",
        )

    youth_m = float(pivot_unemp.loc["14-24", "M"])
    youth_f = float(pivot_unemp.loc["14-24", "F"])
    senior_f = float(pivot_inf.loc["45+", "F"])
    senior_m = float(pivot_inf.loc["45+", "M"])

    ax2.annotate(
        f"Foco 1: Desempleo juvenil\n{youth_m:.1f}% (M) / {youth_f:.1f}% (F)",
        xy=(0, max(inc_m[0], inc_f[0]) + 220),
        xytext=(0.05, max(inc_m + inc_f) * 0.81),
        ha="center",
        fontsize=8.2,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FFF4E5", "edgecolor": "#D97746"},
        arrowprops={"arrowstyle": "->", "color": "#D97746", "lw": 1.2},
    )
    ax2.annotate(
        f"Foco 2: Informalidad 45+\n{senior_f:.1f}% (F) vs {senior_m:.1f}% (M)",
        xy=(2 + w / 2, inc_f[2] + 190),
        xytext=(2.02, max(inc_m + inc_f) * 1.14),
        ha="center",
        fontsize=8.2,
        bbox={"boxstyle": "round,pad=0.35", "facecolor": "#FDECEC", "edgecolor": "#9B1B1B"},
        arrowprops={"arrowstyle": "->", "color": "#9B1B1B", "lw": 1.2},
    )
    ax2.legend(
        loc="upper left", frameon=True, facecolor="white", framealpha=0.95, fontsize=8.5
    )

    fig.suptitle(
        "Peru Labor Data Platform: Del Dato Oficial INEI al Insight Ejecutivo",
        fontsize=13.5,
        fontweight="bold",
        color="#9B1B1B",
        y=0.985,
    )
    plt.tight_layout(rect=[0, 0.03, 1, 0.94])
    fig.text(
        0.5,
        0.008,
        "Fuente: INEI EPEN Módulo 76 (trimestres calendario no superpuestos). "
        "Generado de forma auditable desde Gold marts (dbt + DuckDB/BigQuery).",
        ha="center",
        fontsize=8,
        color="#666666",
    )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(output_path, dpi=180)
    plt.close(fig)
    return output_path


def _validate_chart_output_path(
    output_path: Path, allowed_output_dir: Path | None = None
) -> Path:
    """Validate that chart output is a .png file within allowed_output_dir when specified."""
    resolved = output_path.resolve()
    if resolved.suffix.lower() != ".png":
        raise ValueError(f"Expected a .png output path, got: {output_path.name}")
    if allowed_output_dir is not None:
        base_resolved = allowed_output_dir.resolve()
        if not resolved.is_relative_to(base_resolved):
            raise ValueError(
                f"Output path '{output_path}' escapes allowed directory '{allowed_output_dir}'."
            )
    return resolved


def generate_and_audit_insights_chart(
    duckdb_path: Path,
    output_path: Path,
    audit_log_path: Path | None = None,
    allowed_output_dir: Path | None = None,
    region_name: str = "Lima Metropolitana",
) -> ChartAuditEvent:
    """Query Gold marts, render PNG, compute SHA-256, and append JSONL audit record."""
    resolved_output = _validate_chart_output_path(output_path, allowed_output_dir)
    annual_df, age_df = fetch_chart_datasets(duckdb_path, region_name=region_name)
    render_labor_insights_chart(annual_df, age_df, resolved_output)
    output_sha256 = compute_file_sha256(resolved_output)

    latest_y = int(age_df["survey_year"].iloc[0])
    latest_q = int(age_df["survey_quarter"].iloc[0])
    event = ChartAuditEvent(
        run_id=str(uuid4()),
        timestamp_utc=utc_now_iso(),
        source_database=duckdb_path.name,
        source_tables=["mart_labor_kpis_annual", "mart_labor_kpis_age_group"],
        output_image=resolved_output.name,
        output_sha256=output_sha256,
        total_records_represented=int(annual_df["sample_records"].sum()),
        latest_period=f"{latest_y}-Q{latest_q}",
    )

    if audit_log_path is not None:
        audit_log_path.parent.mkdir(parents=True, exist_ok=True)
        with audit_log_path.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(asdict(event), ensure_ascii=False) + "\n")

    return event


if __name__ == "__main__":
    settings = get_settings()
    db_path = settings.processed_data_dir / "peru_labor.duckdb"
    assets_dir = Path("docs/assets")
    img_path = assets_dir / "labor_insights_2023_2026.png"
    audit_log = settings.audit_log_dir / "reporting_audit.jsonl"

    audit_event = generate_and_audit_insights_chart(
        duckdb_path=db_path,
        output_path=img_path,
        audit_log_path=audit_log,
        allowed_output_dir=assets_dir,
    )
    print(
        f"Auditable chart generated: {audit_event.output_image} "
        f"(sha256={audit_event.output_sha256[:12]}..., "
        f"records={audit_event.total_records_represented})"
    )
