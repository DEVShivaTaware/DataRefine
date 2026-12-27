# Proposed initial commit

334 candidate files from Git's tracked and nonignored untracked paths. No files staged. The private snapshot in `logs/publication23.json` records byte lengths and SHA-256 hashes. Reconcile changes before staging.

Include source, SQL, synthetic tests, build recipes, CI, documentation, three notebooks and reviewed reports. The ten CSVs are aggregate tables including product labels and a cleaning operation summary. Customer reports summarize groups. Data and log directories retain placeholders only. Keep the 681 MiB build, credentials, workbooks, transaction rows, database storage and diagnostic logs local.

<details><summary>.github (3)</summary>

- `.github/dependabot.yml`
- `.github/workflows/.gitkeep`
- `.github/workflows/ci.yml`

</details>

<details><summary>Root (14)</summary>

- `.env.example`
- `.gitattributes`
- `.gitignore`
- `AGENTS.md`
- `CHANGELOG.md`
- `CONTRIBUTING.md`
- `LICENSE`
- `PROJECT_PLAN.md`
- `README.md`
- `SECURITY.md`
- `compose.yaml`
- `pyproject.toml`
- `requirements-dev.txt`
- `requirements.txt`

</details>

<details><summary>data (3)</summary>

- `data/processed/.gitkeep`
- `data/raw/.gitkeep`
- `data/rejected/.gitkeep`

</details>

<details><summary>docs (51)</summary>

- `docs/.gitkeep`
- `docs/ACCESSIBILITY.md`
- `docs/ACCESSIBILITY_VERIFICATION.md`
- `docs/ADAPTIVE_PROFILING.md`
- `docs/ADAPTIVE_VISUALIZATION.md`
- `docs/APPLICATION_SETTINGS.md`
- `docs/BUSINESS_ANALYTICS_DASHBOARD.md`
- `docs/BUSINESS_METRICS.md`
- `docs/CLEANING_POLICY.md`
- `docs/DATABASE_ARCHITECTURE.md`
- `docs/DATABASE_EXPLORER.md`
- `docs/DATABASE_LOADING.md`
- `docs/DATASET_EXPLORER.md`
- `docs/DATASET_LIBRARY.md`
- `docs/DATASET_VERSIONING.md`
- `docs/DATA_CLEANING_DASHBOARD.md`
- `docs/DATA_DICTIONARY.md`
- `docs/DATA_PROFILING_DASHBOARD.md`
- `docs/DATA_QUALITY_ASSESSMENT.md`
- `docs/DOCKER_SECURITY_CHECKPOINT.md`
- `docs/DYNAMIC_DATASET_IMPORT.md`
- `docs/GENERIC_CLEANING_ENGINE.md`
- `docs/GENERIC_DATABASE_STORAGE.md`
- `docs/GUI_ARCHITECTURE.md`
- `docs/GUI_DESIGN_SYSTEM.md`
- `docs/GUI_PERFORMANCE_OPTIMIZATION.md`
- `docs/GUI_TESTING.md`
- `docs/INITIAL_COMMIT_INVENTORY.md`
- `docs/MEMORY_STABILITY.md`
- `docs/PACKAGING_REQUIREMENTS.md`
- `docs/PERFORMANCE_BENCHMARKS.md`
- `docs/PIPELINE_AUTOMATION.md`
- `docs/PIPELINE_MONITOR.md`
- `docs/PORTFOLIO.md`
- `docs/PROCESSED_DATA_DICTIONARY.md`
- `docs/PUBLICATION_CHECKLIST.md`
- `docs/REAL_TIME_SYNCHRONIZATION.md`
- `docs/RELEASE_READINESS.md`
- `docs/REPORT_CENTER.md`
- `docs/SECURITY.md`
- `docs/SECURITY_AUDIT_FINAL.md`
- `docs/SYNCHRONIZATION_RECOVERY.md`
- `docs/SYSTEM_HEALTH.md`
- `docs/TESTING.md`
- `docs/THREAT_MODEL.md`
- `docs/USER_GUIDE.md`
- `docs/VISUALIZATION.md`
- `docs/WINDOWS_BUILD.md`
- `docs/WORKBOOK_RECOVERY.md`
- `docs/screenshots/overview.png`
- `docs/screenshots/profiling.png`

</details>

<details><summary>logs (1)</summary>

- `logs/.gitkeep`

</details>

<details><summary>notebooks (4)</summary>

- `notebooks/.gitkeep`
- `notebooks/01_data_profiling.ipynb`
- `notebooks/02_data_cleaning.ipynb`
- `notebooks/03_business_analysis.ipynb`

</details>

<details><summary>reports (52)</summary>

- `reports/analysis/.gitkeep`
- `reports/analysis/analysis_summary.json`
- `reports/analysis/country_performance.csv`
- `reports/analysis/customer_contribution_summary.csv`
- `reports/analysis/customer_rfm_segments.csv`
- `reports/analysis/executive_findings.md`
- `reports/analysis/executive_findings.pdf`
- `reports/analysis/monthly_growth.csv`
- `reports/analysis/monthly_sales_performance.csv`
- `reports/analysis/product_cancellation_analysis.csv`
- `reports/analysis/product_performance.csv`
- `reports/analysis/product_sales_concentration.csv`
- `reports/analysis/sql_findings.md`
- `reports/charts/.gitkeep`
- `reports/charts/monthly_sales_performance.png`
- `reports/charts/monthly_sales_performance.svg`
- `reports/charts/product_sales_concentration.png`
- `reports/charts/product_sales_concentration.svg`
- `reports/charts/profiling/01_missing_value_percentages.png`
- `reports/charts/profiling/02_quantity_distribution.png`
- `reports/charts/profiling/03_price_distribution.png`
- `reports/charts/profiling/04_quantity_iqr_boxplot.png`
- `reports/charts/profiling/05_price_iqr_boxplot.png`
- `reports/charts/profiling/06_monthly_transaction_volume.png`
- `reports/charts/profiling/07_top_ten_countries.png`
- `reports/charts/profiling/08_hourly_transaction_activity.png`
- `reports/charts/top_10_product_performance.png`
- `reports/charts/top_10_product_performance.svg`
- `reports/charts/visualization_manifest.json`
- `reports/pipeline/pipeline_execution_report.md`
- `reports/pipeline/pipeline_run_summary.json`
- `reports/quality/.gitkeep`
- `reports/quality/before_after_comparison.csv`
- `reports/quality/cleaned_profile.json`
- `reports/quality/cleaning_log.csv`
- `reports/quality/cleaning_operations.json`
- `reports/quality/cleaning_summary.json`
- `reports/quality/data_quality_report.md`
- `reports/quality/database_load_report.md`
- `reports/quality/database_load_summary.json`
- `reports/quality/database_reconciliation.json`
- `reports/quality/dataset_metadata.json`
- `reports/quality/dependency_audit.json`
- `reports/quality/duplicate_policy_comparison.json`
- `reports/quality/profile_distributions.json`
- `reports/quality/publication_readiness.json`
- `reports/quality/quality_profile.json`
- `reports/quality/quality_profile.md`
- `reports/quality/reproducibility_benchmark.json`
- `reports/quality/security_audit.json`
- `reports/quality/security_audit.md`
- `reports/quality/test_summary.json`

</details>

<details><summary>scripts (18)</summary>

- `scripts/.gitkeep`
- `scripts/DataRefine.cs`
- `scripts/acquire_dataset.py`
- `scripts/audit_dataset.py`
- `scripts/benchmark_isolated.py`
- `scripts/build_launcher.ps1`
- `scripts/build_windows.ps1`
- `scripts/clean_dataset.py`
- `scripts/connect_windows.ps1`
- `scripts/demo_sync.py`
- `scripts/generate_visualizations.py`
- `scripts/init_customer_key.py`
- `scripts/load_database.py`
- `scripts/plot_gui_memory.py`
- `scripts/profile_dataset.py`
- `scripts/profile_gui.py`
- `scripts/run_analysis.py`
- `scripts/setup_database.py`

</details>

<details><summary>sql (14)</summary>

- `sql/.gitkeep`
- `sql/analysis/01_monthly_sales_performance.sql`
- `sql/analysis/02_country_performance.sql`
- `sql/analysis/03_product_performance.sql`
- `sql/analysis/04_customer_contribution.sql`
- `sql/analysis/05_monthly_growth.sql`
- `sql/analysis/06_product_cancellation_analysis.sql`
- `sql/analysis/07_customer_rfm_segmentation.sql`
- `sql/analysis/08_product_sales_concentration.sql`
- `sql/migrations/001_create_schema.sql`
- `sql/migrations/002_create_tables.sql`
- `sql/migrations/003_create_indexes.sql`
- `sql/migrations/004_configure_permissions.sql`
- `sql/migrations/005_grant_temp_staging.sql`

</details>

<details><summary>src (133)</summary>

- `src/datarefine/__init__.py`
- `src/datarefine/__main__.py`
- `src/datarefine/acquisition.py`
- `src/datarefine/analysis/__init__.py`
- `src/datarefine/analysis/executive.py`
- `src/datarefine/analysis/metrics.py`
- `src/datarefine/analysis/query_runner.py`
- `src/datarefine/analysis/reporting.py`
- `src/datarefine/analysis/visualization.py`
- `src/datarefine/audit.py`
- `src/datarefine/cleaning/__init__.py`
- `src/datarefine/cleaning/business_rules.py`
- `src/datarefine/cleaning/date_standardization.py`
- `src/datarefine/cleaning/duplicates.py`
- `src/datarefine/cleaning/missing_values.py`
- `src/datarefine/cleaning/models.py`
- `src/datarefine/cleaning/numeric_validation.py`
- `src/datarefine/cleaning/outliers.py`
- `src/datarefine/cleaning/pipeline.py`
- `src/datarefine/cleaning/privacy.py`
- `src/datarefine/cleaning/text_standardization.py`
- `src/datarefine/cli.py`
- `src/datarefine/config.py`
- `src/datarefine/currency.py`
- `src/datarefine/database/__init__.py`
- `src/datarefine/database/configuration.py`
- `src/datarefine/database/connection.py`
- `src/datarefine/database/docker.py`
- `src/datarefine/database/load_validation.py`
- `src/datarefine/database/loader.py`
- `src/datarefine/database/migrations.py`
- `src/datarefine/database/provision.py`
- `src/datarefine/database/reconciliation.py`
- `src/datarefine/database/staging.py`
- `src/datarefine/database/verify.py`
- `src/datarefine/generation.py`
- `src/datarefine/gui/__init__.py`
- `src/datarefine/gui/aggregate_export.py`
- `src/datarefine/gui/application.py`
- `src/datarefine/gui/business_controller.py`
- `src/datarefine/gui/business_data.py`
- `src/datarefine/gui/business_views.py`
- `src/datarefine/gui/catalog.py`
- `src/datarefine/gui/clean_controller.py`
- `src/datarefine/gui/clean_data.py`
- `src/datarefine/gui/clean_views.py`
- `src/datarefine/gui/desk.py`
- `src/datarefine/gui/explore.py`
- `src/datarefine/gui/explorer.py`
- `src/datarefine/gui/health.py`
- `src/datarefine/gui/inventory.py`
- `src/datarefine/gui/library.py`
- `src/datarefine/gui/live.py`
- `src/datarefine/gui/monitor.py`
- `src/datarefine/gui/page_export.py`
- `src/datarefine/gui/preferences.py`
- `src/datarefine/gui/profile_controller.py`
- `src/datarefine/gui/profile_data.py`
- `src/datarefine/gui/profile_views.py`
- `src/datarefine/gui/qml/ActionTile.qml`
- `src/datarefine/gui/qml/Adaptive.qml`
- `src/datarefine/gui/qml/AuditSteps.qml`
- `src/datarefine/gui/qml/Badge.qml`
- `src/datarefine/gui/qml/Breakdown.qml`
- `src/datarefine/gui/qml/BusinessPage.qml`
- `src/datarefine/gui/qml/BusinessTable.qml`
- `src/datarefine/gui/qml/Choice.qml`
- `src/datarefine/gui/qml/CleanPage.qml`
- `src/datarefine/gui/qml/DatabaseView.qml`
- `src/datarefine/gui/qml/DeskGrid.qml`
- `src/datarefine/gui/qml/DeskPage.qml`
- `src/datarefine/gui/qml/ExplorerPage.qml`
- `src/datarefine/gui/qml/FilterTray.qml`
- `src/datarefine/gui/qml/Heading.qml`
- `src/datarefine/gui/qml/HealthPage.qml`
- `src/datarefine/gui/qml/InfoCard.qml`
- `src/datarefine/gui/qml/Kpi.qml`
- `src/datarefine/gui/qml/LineDetails.qml`
- `src/datarefine/gui/qml/Lineage.qml`
- `src/datarefine/gui/qml/Main.qml`
- `src/datarefine/gui/qml/MonitorPage.qml`
- `src/datarefine/gui/qml/Notice.qml`
- `src/datarefine/gui/qml/Overview.qml`
- `src/datarefine/gui/qml/PageFrame.qml`
- `src/datarefine/gui/qml/Panel.qml`
- `src/datarefine/gui/qml/ProfilePage.qml`
- `src/datarefine/gui/qml/ProfilePlot.qml`
- `src/datarefine/gui/qml/ProfileTable.qml`
- `src/datarefine/gui/qml/Relations.qml`
- `src/datarefine/gui/qml/ReportShelf.qml`
- `src/datarefine/gui/qml/SearchBox.qml`
- `src/datarefine/gui/qml/SettingsPage.qml`
- `src/datarefine/gui/qml/Sidebar.qml`
- `src/datarefine/gui/qml/Skeleton.qml`
- `src/datarefine/gui/qml/SlimBar.qml`
- `src/datarefine/gui/qml/SyncPanel.qml`
- `src/datarefine/gui/qml/TablesPage.qml`
- `src/datarefine/gui/qml/Theme.qml`
- `src/datarefine/gui/qml/TopBar.qml`
- `src/datarefine/gui/qml/TransactionGrid.qml`
- `src/datarefine/gui/reports.py`
- `src/datarefine/gui/resources/charts/LICENSE`
- `src/datarefine/gui/resources/charts/NOTICE`
- `src/datarefine/gui/resources/charts/business.js`
- `src/datarefine/gui/resources/charts/echarts.min.js`
- `src/datarefine/gui/resources/charts/index.html`
- `src/datarefine/gui/resources/charts/plot.js`
- `src/datarefine/gui/resources/charts/profile.js`
- `src/datarefine/gui/snapshot.py`
- `src/datarefine/gui/sync_bundle.py`
- `src/datarefine/gui/tables.py`
- `src/datarefine/isolated.py`
- `src/datarefine/pipeline.py`
- `src/datarefine/pipeline_events.py`
- `src/datarefine/pipeline_models.py`
- `src/datarefine/pipeline_publication.py`
- `src/datarefine/pipeline_state.py`
- `src/datarefine/profiling.py`
- `src/datarefine/profiling_bins.py`
- `src/datarefine/profiling_charts.py`
- `src/datarefine/profiling_extended.py`
- `src/datarefine/quality_assessment.py`
- `src/datarefine/runtime.py`
- `src/datarefine/sync_engine.py`
- `src/datarefine/sync_source.py`
- `src/datarefine/sync_store.py`
- `src/datarefine/tabular/__init__.py`
- `src/datarefine/tabular/charts.py`
- `src/datarefine/tabular/engine.py`
- `src/datarefine/tabular/library.py`
- `src/datarefine/tabular/source.py`
- `src/datarefine/tabular/storage.py`
- `src/datarefine/validation.py`

</details>

<details><summary>tests (35)</summary>

- `tests/gui/test_business.py`
- `tests/gui/test_clean_dashboard.py`
- `tests/gui/test_desks.py`
- `tests/gui/test_desktop.py`
- `tests/gui/test_explorer.py`
- `tests/gui/test_gui_lifetimes.py`
- `tests/gui/test_monitor_boundary.py`
- `tests/gui/test_monitor_gui.py`
- `tests/gui/test_overview.py`
- `tests/gui/test_preferences.py`
- `tests/gui/test_profile_dashboard.py`
- `tests/test_acquisition.py`
- `tests/test_analysis.py`
- `tests/test_audit.py`
- `tests/test_cleaning_pipeline.py`
- `tests/test_cleaning_rules.py`
- `tests/test_cli.py`
- `tests/test_config.py`
- `tests/test_currency.py`
- `tests/test_database.py`
- `tests/test_inspection.py`
- `tests/test_loader.py`
- `tests/test_monitor.py`
- `tests/test_numerics.py`
- `tests/test_pipeline.py`
- `tests/test_pipeline_state.py`
- `tests/test_profiling.py`
- `tests/test_publication_qa.py`
- `tests/test_release_qa.py`
- `tests/test_reproducibility.py`
- `tests/test_security.py`
- `tests/test_sync.py`
- `tests/test_tabular.py`
- `tests/test_visualization.py`
- `tests/test_windows_packaging.py`

</details>

<details><summary>windows (6)</summary>

- `windows/DataRefine.spec`
- `windows/NOTICE.txt`
- `windows/check_bundle.py`
- `windows/entry.py`
- `windows/icon.py`
- `windows/verify_desktop.py`

</details>

