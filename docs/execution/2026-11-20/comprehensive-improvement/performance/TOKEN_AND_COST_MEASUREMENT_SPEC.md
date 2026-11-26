# Token and cost measurement specification (PROPOSED; no values exist)

| Metric | Definition | Captured today | Note |
|---|---|---|---|
| Input / output tokens per call | provider `usage_metadata` | yes, `callbacks.py:151-160` sums into each model span and `totals` | 0 in all existing reports (no model ran) |
| Tokens per node / per journey | sum over spans | yes | — |
| Model calls per journey | count of model spans | yes | bounded by `ModelCallLimitMiddleware` |
| Retry token overhead | tokens of failed attempts | partly (spans exist; attempt label missing) | link spans to OD-4 attempt number |
| Estimated cost | tokens × published per-token price for the exact model id, price and date recorded | **no** | must cite the price source and date; never presented as actual |
| Actual provider-reported cost | billing export | **no** | separate from estimates |
| Cost per successful task | total cost / journeys reaching plan_finalized | no | needs live runs |

Rules: no fabricated token or cost values; estimates always labelled ESTIMATED with price source and date;
free-tier usage reported as tokens, not money.
