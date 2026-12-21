"""Configuration settings for the Peru Labor Data Platform."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env file."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: Literal["local", "gcp"] = "local"
    raw_data_dir: Path = Path("data/raw")
    processed_data_dir: Path = Path("data/processed")

    gcp_project_id: str | None = None
    gcp_location: str = "US"
    gcs_bucket_name: str | None = None
    bq_dataset_bronze: str = "epen_bronze"
    bq_dataset_silver: str = "epen_silver"
    bq_dataset_gold: str = "epen_gold"


def get_settings() -> Settings:
    """Return a validated Settings instance."""
    return Settings()
