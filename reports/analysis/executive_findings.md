# DataRefine | Executive findings

*UCI Online Retail II | audited ETL and read-only SQL analysis*

## Objective and dataset

DataRefine turns the UCI Online Retail II workbook into an audited PostgreSQL dataset for reproducible exploratory analysis. All 1,067,371 records were retained; 0 were removed and 0 quarantined. It flagged 34,335 exact repeats and retained 243,007 lines without customer IDs.

## Candidate metrics

Monetary amounts are denominated in pounds sterling (GBP), as specified by the UCI Online Retail II dataset documentation. Original price values are preserved without currency conversion. Candidate sales and cancellation metrics are analytical classifications and should not be interpreted as audited accounting revenue.

**Gross:** £20,047,619.440 | **Cancellation value:** £1,527,041.430 | **Net:** £18,520,578.010. The full signed amount across all classifications was £19,287,250.568.

## Five observed findings

1. Geographic concentration: United Kingdom contributed 85.69% of gross candidate sales (£17,179,301.330).
2. Product concentration: 1,035 of 4,873 qualifying products (21.24%) reached 80% of gross candidate sales. The observed share does not establish an 80/20 rule.
3. Customer mix: the top 59 ranked identifiable customers contributed 32.02% of identifiable-customer gross; 1,312 of 5,852 identifiable purchasers (22.42%) were in the descriptive at-risk RFM segment.
4. Time pattern: 2011-11 was the highest complete month by gross candidate sales (£1,456,671.430). First and last months are partial.
5. Gross versus net: stock code 23843 had £168,469.600 gross candidate sales and £0.000 net candidate sales. Cancellation candidates are not matched to purchases.

## Implications and sensitivity

The geography and portfolio concentration point to focused operational review; the RFM group suggests a cohort to investigate. These historical associations do not establish causation or forecast future behavior.

Excluding 34,335 flagged exact repeats would lower candidate net by £400,724.360, from £18,520,578.010 to £18,119,853.650. Repeated records may be legitimate.

## Limits

Tax, fulfillment and matched returns are unknown. Missing customer IDs and partial edge months limit interpretation; outliers remain included.

## Charts

[Monthly performance](../charts/monthly_sales_performance.png) · [Top 10 products](../charts/top_10_product_performance.png) · [Product concentration](../charts/product_sales_concentration.png)
