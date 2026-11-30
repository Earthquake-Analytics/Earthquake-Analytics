# Part H — Association rule mining

## Method

Each cleaned catalog row is one transaction containing exactly one `field=value` item for each selected field: `DepthBand`, `MagnitudeBand`, `RegionGroup`, `DayNightBand`, `QualityBand`, `type`, `net`. Missing or whitespace-only category values are represented explicitly as `<MISSING>` instead of dropping those events.

The script one-hot encodes these transaction items and applies Apriori with itemsets capped at three items. It does not use event IDs, raw coordinates, continuous measurements, or magnitude/depth-derived Boolean flags. Rules are ranked by lift, then confidence and support; at most 100 are exported.

- Transactions: 14,957.
- One-hot categorical items: 28.
- Selected minimum support: 0.01.
- Selected minimum confidence: 0.90.
- Frequent itemsets at selected support: 248 (233 with more than one item).
- Rules at selected thresholds: 245; rules exported: 100.

### Threshold experiment

| Min support | Min confidence | Frequent itemsets | Rules found |
|---:|---:|---:|---:|
| 0.05 | 0.60 | 178 | 374 |
| 0.05 | 0.75 | 178 | 273 |
| 0.05 | 0.90 | 178 | 177 |
| 0.02 | 0.60 | 207 | 415 |
| 0.02 | 0.75 | 207 | 306 |
| 0.02 | 0.90 | 207 | 201 |
| 0.01 | 0.60 | 248 | 470 |
| 0.01 | 0.75 | 248 | 360 |
| 0.01 | 0.90 | 248 | 245 |

### Metric interpretation from an actual result

Example strongest exported rule: `RegionGroup=Antarctic/Southern Ocean` → `DepthBand=Shallow (<70 km) AND net=us`.
- Support = 0.0126 (1.26%): this exact antecedent-and-consequent combination occurs in that share of all event transactions.
- Confidence = 1.0000 (100.00%): among transactions containing the antecedent, that share also contains the consequent.
- Lift = 1.2790: the consequent occurs 1.28 times as often with this antecedent as its overall frequency would suggest (lift > 1 indicates positive association; lift = 1 indicates independence).

Support measures prevalence of the whole rule in all transactions. Confidence is the conditional share of antecedent transactions that also contain the consequent. Lift compares that confidence with the consequent's overall prevalence. For example, lift 1.5 means the consequent appears 1.5 times as frequently as its unconditional rate among antecedent transactions; it does not mean a 50% earthquake risk.

## Limitations

- **Association does not imply causation.** These co-occurrences do not identify physical causes or mechanisms.
- The rules describe the selected catalog only and **cannot predict earthquakes**, their timing, location, or magnitude.
- Source selection is limited to global catalog events from 2024–2025 with magnitude at least 4.5. Results may not transfer to smaller events or other periods.
- `RegionGroup`, `QualityBand`, and the other bands are project-defined summaries, not official USGS classifications.
- Support filtering reduces the influence of very rare patterns, but rare categories and changes in catalog reporting can still make apparent associations unstable.

## Outputs and reproducibility

- Rules: `association_rules.csv`.
- Metrics/settings: `association_metrics.json`.
- Chart: `top_item_support.png`.
- Chart: `threshold_experiment.png`.
- Chart: `strongest_rules_by_lift.png`.
- Run from the project root: `.\.venv\Scripts\python.exe src\association_mining\association_rules.py`.
- Input SHA-256: `a8600120f0e03672f85b7f88a94a74cf5a4a17a227acdea3433f19fade4a64c1`.
- Generated UTC: `2026-10-31T19:42:42Z`.
