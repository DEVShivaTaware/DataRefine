CREATE INDEX transaction_items_invoice_idx ON datarefine.transaction_items (invoice_number);
CREATE INDEX transaction_items_stock_idx ON datarefine.transaction_items (stock_code);
CREATE INDEX transaction_items_date_idx ON datarefine.transaction_items (invoice_date);
CREATE INDEX transaction_items_run_idx ON datarefine.transaction_items (pipeline_run_id);
CREATE INDEX transaction_items_type_idx ON datarefine.transaction_items (transaction_type);
CREATE INDEX invoices_customer_idx ON datarefine.invoices (customer_key);
CREATE INDEX invoices_country_idx ON datarefine.invoices (country);
