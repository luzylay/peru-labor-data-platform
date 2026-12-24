# Security Policy & Threat Model

`peru-labor-data-platform` is designed with **defense-in-depth** to protect data integrity, prevent malicious injection, and isolate every execution layer.

## 1. Threat Model & Active Mitigations

| Attack Surface | Threat Scenario | Active Control in This Repository |
| :--- | :--- | :--- |
| **Raw File Ingestion (`.zip` / `.csv`)** | Malicious archives (*Zip-Slip* path traversal, *Zip-Bomb* memory exhaustion, formula/code injection, poisoned values). | Strict archive member path validation (blocks `..` and absolute paths), 250 MB decompression cap, directory containment (`allowed_raw_dir` / `allowed_output_dir`), strict categorical allowlist mapping (`REGION_MAP`, `SEX_MAP`, `EMPLOYMENT_MAP`), SHA-256 checksums, and JSONL audit logs. |
| **SQL / Text-to-SQL Interface** | SQL injection, stacked queries (`; DROP TABLE`), DuckDB file/env exfiltration (`COPY`, `read_parquet`, `getenv`), unauthorized access to Bronze/Silver. | Defense-in-depth: static guardrails (`text_to_sql/guardrails.py`), explicit Gold-only table allowlist (`text_to_sql/executor.py`), DuckDB C++ engine sandbox (`read_only=True`, `enable_external_access=False`), mandatory `LIMIT` row cap, append-only JSONL query auditing, and automated CI security evals (100% adversarial block rate). |
| **Governed AI Agent Runtime & Analytics** | Prompt injection invoking arbitrary tools, extra/poisoned tool arguments, infinite agent loops, context rot, or unsafe pickle model deserialization. | Explicit read-only `GovernedToolRegistry` (`text_to_sql/tools.py`) with Pydantic `ConfigDict(extra="forbid")`, bounded `GovernedAgentRuntime` (`max_steps <= 5`), sliding memory window (`BoundedConversationMemory`), append-only JSONL traces (`agent_traces.jsonl`), and zero `.pkl`/`.joblib` model files in `analytics/labor_ml.py`. |
| **Data Warehouse & Cloud (BigQuery)** | Excessive billing, unauthorized writes, or credential leaks. | `credentials/`, `*service-account*.json`, `.env`, and `profiles.yml` excluded in `.gitignore` and `.dockerignore`; dbt `maximum_bytes_billed: 100000000` (100 MB cap); OpenTofu/Terraform IAM blueprint isolates Ingestion, dbt, and read-only Gold Text-to-SQL into 3 separate least-privilege Service Accounts. |
| **CI/CD & External Pull Requests** | Supply-chain CVEs, untrusted fork code stealing secrets or pushing to `main`. | `permissions: contents: read` (least privilege), no `pull_request_target`, zero cloud secrets exposed to PR workflows, `pip-audit` CVE scanning, Ruff Bandit (`S`) static security rules, and SQLFluff linting. |
| **Container Runtime** | Container escape or root file tampering. | Minimal `python:3.11-slim` image running as unprivileged non-root `appuser` (UID `10001`) with patched `pip`/`setuptools` and strict `.dockerignore`. |

## 2. Recommended GitHub Repository Settings (Owner Checklist)

To protect `main` against unauthorized external changes:
1. Enable **Branch Protection** on `main` (*Settings -> Branches -> Add rule*):
   - Require a pull request before merging.
   - Require status checks to pass (`CI / lint-and-test`).
   - Do not allow force pushes or branch deletions.
2. Under *Settings -> Actions -> General*:
   - Require approval for all outside collaborators before running workflows on forks.
3. Never commit service-account JSON keys or `.env` files. Rotate any key immediately in GCP IAM if exposure is ever suspected.

## 3. Reporting a Vulnerability

If you discover a security issue, please open a private security advisory in GitHub (*Security -> Advisories -> Report a vulnerability*) instead of a public issue.
