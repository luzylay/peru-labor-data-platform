# GCP Infrastructure as Code (OpenTofu / Terraform)

Optional cloud deployment blueprint for Google Cloud Storage (Bronze) and BigQuery (Bronze/Silver/Gold) with strict least-privilege IAM.

> [!NOTE]
> Deploying this blueprint is **optional**. The entire platform runs 100% free locally and in GitHub Actions using Parquet + DuckDB + dbt without requiring a GCP billing account or credit card.

## Security & Cost Controls Built In

1. **Public Access Prevention:** `public_access_prevention = "enforced"` and `uniform_bucket_level_access = true` on the Bronze GCS bucket.
2. **Isolated Least-Privilege Service Accounts:**
   - `sa-epen-ingestion`: write-only access to Bronze GCS and `epen_bronze`.
   - `sa-epen-dbt`: read-only on `epen_bronze`, write on `epen_silver` and `epen_gold`.
   - `sa-epen-text-to-sql`: **read-only strictly on `epen_gold`** (zero access to Bronze, Silver, or GCS).
3. **Authentication Recommendation:** Prefer **Workload Identity Federation (OIDC)** over exported JSON service-account keys.
4. **Cost Guardrails:** Non-current object version cleanup (`bronze_retention_days = 90`). Before applying in a billed project, also configure a GCP Billing Budget Alert (e.g., \$1-\$5 USD) and BigQuery `maximum_bytes_billed`.

## Usage (When Ready to Deploy)

```bash
cd infra/gcp
tofu init   # or: terraform init
tofu plan -var="project_id=YOUR_PROJECT_ID" -var="bronze_bucket_name=YOUR_UNIQUE_BUCKET"
tofu apply -var="project_id=YOUR_PROJECT_ID" -var="bronze_bucket_name=YOUR_UNIQUE_BUCKET"
```
