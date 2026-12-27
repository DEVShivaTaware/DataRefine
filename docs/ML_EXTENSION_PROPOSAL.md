# Proposed study — customer segments or a monthly forecast?

**Recommended study** — compare K-means with existing RFM rules. The [segment report](../reports/analysis/customer_rfm_segments.csv) covers 5,852 identifiable purchasers. The [monthly series](../reports/analysis/monthly_sales_performance.csv) contains just 25 months, including two flagged partial months. With 23 complete points even a seasonal baseline has few evaluation periods. This is a feasibility study only. Neither model has been implemented.

| Decision | K-means versus RFM | Monthly gross candidate sales forecast |
| --- | --- | --- |
| Learning value | Feature design, distance, scaling and cluster interpretation | Ordered validation, seasonality and baseline selection |
| Statistical background | Euclidean distance, skew, variance, sensitivity to outliers and initialization | Autocorrelation, seasonal effects, forecast errors and small samples |
| Inputs | Recreate one row per identifiable buyer from restricted purchase history. Segment totals alone cannot support clustering. | Use only complete months in date order. Never turn missing observations into zeros. |
| Proposed tools | Existing Pandas and NumPy plus scikit-learn for scaling, clustering and metrics | Pandas for last-month and year-ago baselines. Optional statsmodels for simple exponential smoothing. |
| Preparation | Compute days since last purchase, distinct purchase invoices and gross through a fixed cutoff. Inspect tails, compare log1p with raw values and standardize features. | Keep the same gross definition each month. Inspect December peaks and compare a rolling mean with the last observed month. |
| Evaluation | Compare silhouette, cluster sizes, profiles and agreement across seeds or overlapping resamples using adjusted Rand index. Cross-tabulate clusters against RFM rules. | Use expanding windows with at least 12 prior months, forecast one month ahead and compare MAE in GBP on identical dates against both naive baselines. At most 11 such forecasts are available. |
| Leakage | Rebuild eligibility, scores, preprocessing and features at each cutoff. Keep later purchases out of fitting and model selection. | No random split, centered moving averages, future-filled gaps or tuning on the final holdout. |
| Complexity | Moderate. Requires approved local access and privacy controls. | Low for baselines, high uncertainty for any seasonal model. |
| Interview explanation | Explain why scaling stops spend from dominating distance and why nearby buyers can cross rule thresholds. | Explain what a last-month forecast gets wrong and whether another method consistently improves on it. |

## Proposed experiment

1. Start with the purchase definition in [query 7](../sql/analysis/07_customer_rfm_segmentation.sql). Reserve a later period for an optional descriptive check of repeat purchases. Recompute the RFM reference date from the observation window. Exclude identifiers from features and publish only sufficiently large aggregates.
2. Compare two through eight clusters across multiple starts. Inspect medians in original units. Small or unstable groups and high sensitivity to large orders are reasons to prefer the simpler rules.
3. Compare assignments with the existing rules on the same population. Both methods use the same inputs, so agreement is not independent validation. RFM labels are not ground truth. A later repeat-purchase comparison cannot establish causal impact.
4. Report limitations from missing IDs, unmatched cancellations, retained repeats and the tendency of K-means to favor roughly spherical clusters. Retain the existing rules if clustering provides no stable, interpretable difference.

No dependencies, database changes or interface changes are required for this proposal.
