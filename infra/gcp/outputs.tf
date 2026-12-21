output "bronze_bucket_name" {
  description = "Name of the GCS Bronze bucket."
  value       = google_storage_bucket.bronze.name
}

output "bigquery_datasets" {
  description = "Created BigQuery Medallion datasets."
  value = {
    bronze = google_bigquery_dataset.bronze.dataset_id
    silver = google_bigquery_dataset.silver.dataset_id
    gold   = google_bigquery_dataset.gold.dataset_id
  }
}

output "service_accounts" {
  description = "Least-privilege service account emails."
  value = {
    ingestion   = google_service_account.ingestion.email
    dbt         = google_service_account.dbt.email
    text_to_sql = google_service_account.text_to_sql.email
  }
}
