# Part I — Decision tree classification

## Objective and feature design

A DecisionTreeClassifier assigns a cleaned catalog event to its `MagnitudeBand` category. It classifies recorded catalog events; it does **not** predict future earthquakes.

- Target: `MagnitudeBand`.
- Predictors: `depth`, `latitude`, `longitude`, `Month`, `Hour`, `type`, `net`, `RegionGroup`, `DayNightBand`.
- Excluded: `mag`, the target itself, `IsStrongEvent`, `IsSignificantEvent`, `MagnitudeBand` as a predictor, and all other fields not explicitly listed above.
- Numeric missing values use median imputation; categorical missing values use most-frequent imputation. Both are fitted inside the training pipeline. One-hot encoding ignores unseen categories at prediction time.

## Class distribution and split

| MagnitudeBand | All rows | Train | Test | Test share |
|---|---:|---:|---:|---:|
| Light (4.5-<5.0) | 11,320 | 9,056 | 2,264 | 75.67% |
| Moderate (5.0-<6.0) | 3,393 | 2,714 | 679 | 22.69% |
| Strong (6.0-<7.0) | 218 | 174 | 44 | 1.47% |
| Major (7.0-<8.0) | 25 | 20 | 5 | 0.17% |
| Great (>=8.0) | 1 | 1 | 0 | 0.00% |

Split: 11,965 train / 2,992 test (20% holdout for stratifiable classes), random seed 42.
The singleton class(es) `Great (>=8.0)` were retained in training because it is impossible to place a one-record class in both sides of a stratified train/test split. They have zero holdout support and cannot be evaluated on this test set.

The largest-to-smallest nonzero class count ratio is 11320.0:1. The class distribution is severely imbalanced; aggregate accuracy can therefore hide poor recognition of rare categories.

## Hyperparameter tuning and holdout results

Grid search used 5-fold stratified cross-validation on training rows from classes with enough observations for every fold. The preprocessing pipeline was refit within each fold; the holdout set was not used for tuning.

- Best cross-validation macro F1: 0.2758.
- Selected parameters: `{"class_weight": null, "criterion": "entropy", "max_depth": null, "min_samples_leaf": 5}`.
- Holdout accuracy: 0.6658.
- Holdout macro precision / recall / F1: 0.2259 / 0.2180 / 0.2193.
- Holdout weighted precision / recall / F1: 0.6509 / 0.6658 / 0.6579.

### Class-wise results

| Class | Precision | Recall | F1 | Support |
|---|---:|---:|---:|---:|
| Light (4.5-<5.0) | 0.7734 | 0.7990 | 0.7860 | 2,264 |
| Moderate (5.0-<6.0) | 0.2848 | 0.2680 | 0.2762 | 679 |
| Strong (6.0-<7.0) | 0.0714 | 0.0227 | 0.0345 | 44 |
| Major (7.0-<8.0) | 0.0000 | 0.0000 | 0.0000 | 5 |
| Great (>=8.0) | 0.0000 | 0.0000 | 0.0000 | 0 |

### Confusion matrix

Rows are actual classes and columns are predicted classes, in the class order shown in the distribution table. The image includes all known target classes, including classes with zero holdout support.

## Feature importance

- `latitude`: 0.2929
- `longitude`: 0.2720
- `depth`: 0.1788
- `Hour`: 0.1457
- `Month`: 0.0908

Importances are impurity-based and summed across one-hot columns back to each original input field. They describe this fitted tree and do not establish causal or geophysical importance.

## Limitations

- This models magnitude categories for cataloged events, not earthquake occurrence, future magnitude, warning, or hazard.
- The input catalog includes only events with magnitude at least 4.5 from 2024–2025; generalization beyond that selected sample is not established.
- Magnitude categories are project-defined bins. A category boundary can change the label even for nearby magnitudes.
- Class imbalance is extreme, and the `Great` class has only one record; its class-wise holdout performance is unavailable.
- Location, depth, time, network, and event type are attributes of already recorded events, not validated pre-event predictors.
- Decision trees can overfit, and impurity-based feature importance can favor features with many possible split points.

## Reproducibility and files

- Run: `\.venv\Scripts\python.exe src\decision_tree\decision_tree_analysis.py`.
- Metrics/report: `reports/decision_tree/`.
- Trained pipeline: `models/decision_tree/magnitude_band_decision_tree.joblib`.
- Generated UTC: `2026-10-31T19:49:02Z`.
- Python 3.14.7; pandas 3.1.0; scikit-learn 1.9.1.
