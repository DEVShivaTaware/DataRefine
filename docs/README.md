# DataRefine documentation

## User documentation

Start with the [quick start](../README.md#installation-and-quick-start) and [desktop guide](USER_GUIDE.md). Explore [datasets](DATASET_EXPLORER.md), [profiling](DATA_PROFILING_DASHBOARD.md), [cleaning](DATA_CLEANING_DASHBOARD.md), [business analytics](BUSINESS_ANALYTICS_DASHBOARD.md), [imports](DYNAMIC_DATASET_IMPORT.md), [reports](REPORT_CENTER.md) and [local Windows builds](WINDOWS_BUILD.md).

### Local retail setup

For an isolated study environment only, review [release restrictions](RELEASE_READINESS.md) first. Use Docker Desktop with Linux containers and Compose. From the checkout after the quick start, prepare local secrets and the database as described in [database architecture](DATABASE_ARCHITECTURE.md). Keep `.env` private. The following commands provision local resources and acquire data.

```powershell
.\.venv\Scripts\python.exe scripts\init_customer_key.py
.\.venv\Scripts\python.exe scripts\setup_database.py
.\.venv\Scripts\python.exe scripts\acquire_dataset.py
.\.venv\Scripts\python.exe -m datarefine doctor
.\.venv\Scripts\python.exe -m datarefine run --dry-run
```

Review the plan before starting the [full CLI workflow](PIPELINE_AUTOMATION.md). Offline report review needs none of these steps.

## Technical architecture

[Pipeline](PIPELINE_AUTOMATION.md) · [Database model](DATABASE_ARCHITECTURE.md) · [Loading](DATABASE_LOADING.md) · [GUI](GUI_ARCHITECTURE.md) · [Synchronization](REAL_TIME_SYNCHRONIZATION.md) · [Recovery](SYNCHRONIZATION_RECOVERY.md)

## Data methodology

[Raw dictionary](DATA_DICTIONARY.md) · [Processed dictionary](PROCESSED_DATA_DICTIONARY.md) · [Quality assessment](DATA_QUALITY_ASSESSMENT.md) · [Cleaning policy](CLEANING_POLICY.md) · [Business metrics](BUSINESS_METRICS.md) · [Visualizations](VISUALIZATION.md)

## Testing and security

[Testing and CI](TESTING.md) · [Threat model](THREAT_MODEL.md) · [Security review](SECURITY_AUDIT_FINAL.md) · [Container assessment](DOCKER_SECURITY_CHECKPOINT.md) · [Release readiness](RELEASE_READINESS.md) · [Publication checklist](PUBLICATION_CHECKLIST.md)

## Development history

[Historical records](development/README.md) · [Project plan](../PROJECT_PLAN.md) · [Agent instructions](../AGENTS.md)

## Portfolio and learning

[Portfolio](PORTFOLIO.md) · [CV entry](CV_PROJECT_ENTRY.md) · [Interview exercises](INTERVIEW_GUIDE.md) · [Proposed ML study](ML_EXTENSION_PROPOSAL.md)
