REVOKE ALL ON SCHEMA datarefine FROM PUBLIC;
REVOKE ALL ON ALL TABLES IN SCHEMA datarefine FROM PUBLIC;

GRANT USAGE ON SCHEMA datarefine TO {{WRITER_ROLE}}, {{ANALYST_ROLE}};

GRANT SELECT, INSERT, UPDATE ON
    datarefine.customers, datarefine.products, datarefine.invoices,
    datarefine.pipeline_runs, datarefine.transaction_items
TO {{WRITER_ROLE}};

GRANT SELECT ON
    datarefine.customers, datarefine.products, datarefine.invoices,
    datarefine.pipeline_runs, datarefine.transaction_items
TO {{ANALYST_ROLE}};

ALTER DEFAULT PRIVILEGES IN SCHEMA datarefine
    GRANT SELECT, INSERT, UPDATE ON TABLES TO {{WRITER_ROLE}};
ALTER DEFAULT PRIVILEGES IN SCHEMA datarefine
    GRANT SELECT ON TABLES TO {{ANALYST_ROLE}};
