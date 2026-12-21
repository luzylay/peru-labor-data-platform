terraform {
  required_version = ">= 1.6.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

provider "google" {
  project = var.project_id
  region  = var.region
}

# 1. Hardened GCS Bronze Bucket (no public access, uniform IAM, versioned, lifecycle-capped)
resource "google_storage_bucket" "bronze" {
  name                        = var.bronze_bucket_name
  location                    = var.region
  uniform_bucket_level_access = true
  public_access_prevention    = "enforced"
  force_destroy               = false

  versioning {
    enabled = true
  }

  lifecycle_rule {
    condition {
      days_since_noncurrent_time = var.bronze_retention_days
    }
    action {
      type = "Delete"
    }
  }

  labels = {
    project     = "peru-labor-data-platform"
    layer       = "bronze"
    managed_by  = "opentofu"
  }
}

# 2. Medallion BigQuery Datasets
resource "google_bigquery_dataset" "bronze" {
  dataset_id = "epen_bronze"
  location   = var.region
  labels = {
    layer      = "bronze"
    managed_by = "opentofu"
  }
}

resource "google_bigquery_dataset" "silver" {
  dataset_id = "epen_silver"
  location   = var.region
  labels = {
    layer      = "silver"
    managed_by = "opentofu"
  }
}

resource "google_bigquery_dataset" "gold" {
  dataset_id = "epen_gold"
  location   = var.region
  labels = {
    layer      = "gold"
    managed_by = "opentofu"
  }
}

# 3. Least-Privilege Service Accounts (separated by responsibility)
resource "google_service_account" "ingestion" {
  account_id   = "sa-epen-ingestion"
  display_name = "EPEN Bronze Ingestion Service Account"
}

resource "google_service_account" "dbt" {
  account_id   = "sa-epen-dbt"
  display_name = "EPEN dbt Transformation Service Account"
}

resource "google_service_account" "text_to_sql" {
  account_id   = "sa-epen-text-to-sql"
  display_name = "EPEN Text-to-SQL Read-Only Gold Service Account"
}

# Ingestion SA: write-only to Bronze GCS + editor on Bronze BQ
resource "google_storage_bucket_iam_member" "ingestion_gcs_write" {
  bucket = google_storage_bucket.bronze.name
  role   = "roles/storage.objectCreator"
  member = "serviceAccount:${google_service_account.ingestion.email}"
}

resource "google_bigquery_dataset_iam_member" "ingestion_bq_bronze" {
  dataset_id = google_bigquery_dataset.bronze.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.ingestion.email}"
}

# dbt SA: read Bronze, write Silver & Gold, run BQ jobs
resource "google_bigquery_dataset_iam_member" "dbt_bq_bronze_read" {
  dataset_id = google_bigquery_dataset.bronze.dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.dbt.email}"
}

resource "google_bigquery_dataset_iam_member" "dbt_bq_silver_write" {
  dataset_id = google_bigquery_dataset.silver.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.dbt.email}"
}

resource "google_bigquery_dataset_iam_member" "dbt_bq_gold_write" {
  dataset_id = google_bigquery_dataset.gold.dataset_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_service_account.dbt.email}"
}

resource "google_project_iam_member" "dbt_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.dbt.email}"
}

# Text-to-SQL SA: STRICTLY read-only on Gold dataset ONLY (no Bronze, no Silver, no GCS)
resource "google_bigquery_dataset_iam_member" "text_to_sql_bq_gold_read" {
  dataset_id = google_bigquery_dataset.gold.dataset_id
  role       = "roles/bigquery.dataViewer"
  member     = "serviceAccount:${google_service_account.text_to_sql.email}"
}

resource "google_project_iam_member" "text_to_sql_bq_job_user" {
  project = var.project_id
  role    = "roles/bigquery.jobUser"
  member  = "serviceAccount:${google_service_account.text_to_sql.email}"
}
