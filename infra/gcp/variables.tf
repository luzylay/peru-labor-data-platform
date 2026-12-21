variable "project_id" {
  description = "Google Cloud Platform project ID."
  type        = string
}

variable "region" {
  description = "GCP region/multi-region for GCS and BigQuery (US qualifies for GCS Always Free)."
  type        = string
  default     = "US"
}

variable "bronze_bucket_name" {
  description = "Globally unique name for the GCS Bronze bucket."
  type        = string
}

variable "bronze_retention_days" {
  description = "Days before non-current object versions in Bronze are deleted to control costs."
  type        = number
  default     = 90
}
