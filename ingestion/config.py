"""Configuration settings for the Peru Labor Data Platform."""

from pathlib import Path
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["local", "gcp"] = "local"
    raw_data_dir: Path = Path("data/raw")
    processed_data_dir: Path = Path("data/processed")
    audit_log_dir: Path = Path("logs/audit")

    # Security and governance limits
    max_sql_query_length: int = Field(default=4000, ge=100, le=50000)

    gcp_project_id: str | None = None
    gcp_location: str = "US"
    gcs_bucket_name: str | None = None
    bq_dataset_bronze: str = "epen_bronze"
    bq_dataset_silver: str = "epen_silver"
    bq_dataset_gold: str = "epen_gold"
    google_application_credentials: Path | None = None

    @model_validator(mode="after")
    def validate_gcp_requirements(self) -> "Settings":
        """Fail fast if GCP mode is enabled without required cloud identifiers."""
        if self.environment == "gcp":
            missing = [
                name
                for name, value in (
                    ("GCP_PROJECT_ID", self.gcp_project_id),
                    ("GCS_BUCKET_NAME", self.gcs_bucket_name),
                )
                if not value or value.startswith("your-")
            ]
            if missing:
                raise ValueError(
                    "GCP environment requires valid configuration for: " + ", ".join(missing)
                )
        return self


def get_settings() -> Settings:
    """Return a validated Settings instance."""
    return Settings()
