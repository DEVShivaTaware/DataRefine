CREATE TABLE datarefine.customers (
    customer_key TEXT PRIMARY KEY CHECK (customer_key ~ '^[0-9a-f]{64}$'),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE datarefine.products (
    stock_code TEXT PRIMARY KEY CHECK (stock_code <> ''),
    reference_description TEXT,
    is_administrative_candidate BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE datarefine.invoices (
    invoice_number TEXT PRIMARY KEY CHECK (invoice_number <> ''),
    customer_key TEXT REFERENCES datarefine.customers(customer_key),
    country TEXT NOT NULL CHECK (country <> ''),
    has_cancellation_prefix BOOLEAN NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT invoices_prefix_consistent CHECK (has_cancellation_prefix = (left(invoice_number, 1) = 'C'))
);

CREATE TABLE datarefine.pipeline_runs (
    run_id TEXT PRIMARY KEY CHECK (run_id ~ '^[0-9a-f]{32}$'),
    source_checksum TEXT NOT NULL CHECK (source_checksum ~ '^[0-9a-f]{64}$'),
    processed_checksum TEXT CHECK (processed_checksum ~ '^[0-9a-f]{64}$'),
    audit_run_id TEXT CHECK (audit_run_id ~ '^[0-9a-f]{32}$'),
    duplicate_policy TEXT NOT NULL CHECK (duplicate_policy IN ('flag', 'remove', 'error')),
    started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    completed_at TIMESTAMPTZ,
    status TEXT NOT NULL CHECK (status IN ('pending', 'running', 'completed', 'failed')),
    input_row_count BIGINT CHECK (input_row_count >= 0),
    loaded_row_count BIGINT CHECK (loaded_row_count >= 0),
    rejected_row_count BIGINT CHECK (rejected_row_count >= 0),
    removed_row_count BIGINT CHECK (removed_row_count >= 0),
    signed_line_amount NUMERIC(18,3),
    error_summary TEXT,
    CONSTRAINT pipeline_runs_time_order CHECK (completed_at IS NULL OR completed_at >= started_at),
    CONSTRAINT pipeline_runs_completed_fields CHECK (
        status <> 'completed' OR (
            completed_at IS NOT NULL AND processed_checksum IS NOT NULL
            AND audit_run_id IS NOT NULL AND input_row_count IS NOT NULL
            AND loaded_row_count IS NOT NULL AND rejected_row_count IS NOT NULL
            AND removed_row_count IS NOT NULL AND signed_line_amount IS NOT NULL
            AND input_row_count = loaded_row_count + rejected_row_count + removed_row_count
        )
    )
);

CREATE TABLE datarefine.transaction_items (
    transaction_line_id TEXT PRIMARY KEY CHECK (transaction_line_id ~ '^[0-9a-f]{64}$'),
    source_row_number BIGINT NOT NULL CHECK (source_row_number > 0),
    invoice_number TEXT NOT NULL REFERENCES datarefine.invoices(invoice_number),
    stock_code TEXT NOT NULL REFERENCES datarefine.products(stock_code),
    invoice_date TIMESTAMP(6) WITHOUT TIME ZONE NOT NULL,
    description TEXT,
    quantity INTEGER NOT NULL,
    unit_price NUMERIC(18,3) NOT NULL,
    line_amount NUMERIC(18,3) NOT NULL,
    transaction_type TEXT NOT NULL CHECK (
        transaction_type IN (
            'sale_candidate', 'cancellation_candidate',
            'non_cancellation_negative_quantity', 'zero_price_event',
            'negative_price_adjustment', 'zero_quantity_event', 'ambiguous_event'
        )
    ),
    missing_customer BOOLEAN NOT NULL,
    missing_description BOOLEAN NOT NULL,
    description_imputed BOOLEAN NOT NULL,
    is_placeholder_description BOOLEAN NOT NULL,
    is_exact_duplicate BOOLEAN NOT NULL,
    has_cancellation_prefix BOOLEAN NOT NULL,
    has_negative_quantity BOOLEAN NOT NULL,
    has_zero_quantity BOOLEAN NOT NULL,
    has_zero_price BOOLEAN NOT NULL,
    has_negative_price BOOLEAN NOT NULL,
    is_quantity_outlier BOOLEAN NOT NULL,
    is_price_outlier BOOLEAN NOT NULL,
    is_administrative_candidate BOOLEAN NOT NULL,
    pipeline_run_id TEXT NOT NULL REFERENCES datarefine.pipeline_runs(run_id),
    CONSTRAINT transaction_items_run_source_unique UNIQUE (pipeline_run_id, source_row_number),
    CONSTRAINT transaction_items_exact_amount CHECK (line_amount = quantity * unit_price),
    CONSTRAINT transaction_items_description_consistent CHECK (missing_description = (description IS NULL) AND (NOT description_imputed OR description IS NOT NULL)),
    CONSTRAINT transaction_items_quantity_flags CHECK (has_negative_quantity = (quantity < 0) AND has_zero_quantity = (quantity = 0)),
    CONSTRAINT transaction_items_price_flags CHECK (has_zero_price = (unit_price = 0) AND has_negative_price = (unit_price < 0))
);
