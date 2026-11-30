# Part G — Regression analysis

## Objective and design

This is a retrospective estimate of catalog-reported magnitude for events already present in the extracted USGS catalog. It is not an earthquake forecast or warning model.

- Input: `data\processed\usgs_earthquakes_cleaned.csv`
- Rows used: 14,957 of 14,957; no rows dropped.
- Target: `mag`.
- Training period: UTC 2024 (6,397 events).
- Holdout period: UTC 2025 (8,560 events).
- Source event types:
- `earthquake`: 14,955
- `landslide`: 2
- Input features: `depth`, `latitude`, `longitude`, `nst`, `gap`, `rms`, `RegionGroup`, `type`, `net`.
- Excluded target-derived fields include `MagnitudeBand`, `IsStrongEvent`, `IsSignificantEvent`, and `mag`; `magType` is also excluded because it describes the catalog measurement method.

## Model comparison on the 2025 holdout

| Model | MAE | MSE | RMSE | R² |
|---|---:|---:|---:|---:|
| Training-mean baseline | 0.2635 | 0.1366 | 0.3696 | -0.0021 |
| Simple linear regression | 0.2632 | 0.1364 | 0.3693 | -0.0004 |
| Multiple linear regression | 0.1996 | 0.0862 | 0.2936 | 0.3676 |
| Ridge regression | 0.1991 | 0.0858 | 0.2930 | 0.3703 |
| Random Forest | 0.1777 | 0.0713 | 0.2671 | 0.4768 |

Selected model by lowest holdout RMSE: **Random Forest**.

Its RMSE is 0.2671 versus 0.3696 for the training-mean baseline (a 0.1025, or 27.74%, reduction). This is a modest improvement; the selected model's R² is 0.4768.

MAE and RMSE are in magnitude units; MSE is in squared-magnitude units. Lower is better. R² compares the model with the test-set mean baseline; larger is better, and a negative value means worse than predicting that mean.

## Regression coefficients

The Multiple Linear Regression coefficients are conditional associations after one-hot encoding. Numeric coefficients describe the expected magnitude-unit change for a one-unit increase while holding the other encoded features constant; they are not causal effects.
- `categorical__net_nn`: 0.828799
- `categorical__net_us`: -0.427112
- `categorical__net_ci`: -0.403349
- `categorical__net_nc`: 0.312133
- `categorical__net_ak`: -0.254111
- `categorical__net_tx`: -0.205191
- `numeric__rms`: 0.145454
- `categorical__net_hv`: 0.077040
- `categorical__net_pr`: 0.075948
- `categorical__RegionGroup_Arctic`: -0.029814

## Residuals, multicollinearity, and assumptions

- Multiple-model residual mean: 0.046746; residual standard deviation: 0.289899.
- Exploratory residual outlier count using |residual| > 3 standard deviations: 159 (threshold 0.8697); records were not removed.
- Correlation between fitted values and absolute residuals: 0.3297. This is a descriptive heteroscedasticity signal, not a formal hypothesis test.
- Numeric variance inflation factors (VIF):
- `depth`: 1.093
- `latitude`: 1.287
- `longitude`: 1.158
- `nst`: 1.484
- `gap`: 1.343
- `rms`: 1.021
- Inspect the residual diagnostic plot for non-random patterns, changing spread, and outliers. This observational catalog does not establish normal errors or causality.

## Feature engineering and leakage controls

- The simple model uses raw depth. The multiple experiment uses numeric catalog descriptors plus one-hot encoded `RegionGroup`, `type`, and `net`; missing `nst`, `gap`, and `rms` values are median-imputed inside the fitted training pipeline.
- No preprocessing is fitted on the test period. The chronological 2024 train / 2025 holdout design avoids random future-to-past mixing.
- `nst`, `gap`, and `rms` are post-detection catalog quality descriptors. Their use is acceptable for retrospective estimation but not for a real-time pre-event forecast.
- Differences between training and holdout performance should be interpreted cautiously as possible overfitting or distribution shift; the two-year sample is not enough to establish durable generalization.

## Random Forest feature importance

- `numeric__nst`: 0.4677
- `numeric__gap`: 0.1703
- `numeric__latitude`: 0.1293
- `numeric__depth`: 0.0875
- `numeric__longitude`: 0.0784
- `numeric__rms`: 0.0638
- `categorical__RegionGroup_Western Hemisphere`: 0.0013
- `categorical__net_us`: 0.0010
- `categorical__RegionGroup_Eastern Hemisphere`: 0.0005
- `categorical__net_ak`: 0.0001

Importance indicates how the fitted Random Forest used encoded features in this experiment. It does not show causation or geophysical importance.

## Interpretation and limitations

- The source contains only events with magnitude at least 4.5. Performance applies to this truncated sample and must not be generalized to smaller events.
- There are only two calendar years. Holding out 2025 is more realistic than a random split, but it does not establish performance on future catalogs, regions, or time periods.
- Latitude, longitude, depth, event type, network, and event timing describe cataloged events. They are not a validated pre-event warning feature set; they may only be known during or after event detection and review.
- Magnitude is an instrument/catalog estimate. This model cannot infer damage, hazard, or future earthquake occurrence.
- Event type is included as a categorical predictor. Rare event types have little representation, so their individual model behavior cannot be assessed reliably from this sample.

## Reproducibility

- Generated UTC: `2026-11-19T18:37:42Z`
- Python: `3.14.7`; scikit-learn: `1.9.1`; pandas: `3.1.0`.
- Diagnostic plot: `reports/figures/regression_actual_vs_predicted.svg`.
- Residual diagnostics: `reports/figures/regression_residual_diagnostics.svg`.
- Run from the project root: `.\.venv\Scripts\python.exe src\regression_analysis.py`.
