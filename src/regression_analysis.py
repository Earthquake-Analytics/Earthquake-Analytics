"""Estimate catalog-reported magnitude from non-magnitude event context.

The cleaned source CSV is read-only. Results are written to separate report
files and are an exploratory, retrospective analysis of the filtered catalog.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyRegressor
from sklearn.ensemble import RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "usgs_earthquakes_cleaned.csv"
REPORTS_PATH = PROJECT_ROOT / "reports"
FIGURES_PATH = REPORTS_PATH / "figures"
JSON_REPORT_PATH = REPORTS_PATH / "regression_analysis.json"
MARKDOWN_REPORT_PATH = REPORTS_PATH / "regression_analysis.md"
PLOT_PATH = FIGURES_PATH / "regression_actual_vs_predicted.svg"
RESIDUAL_PLOT_PATH = FIGURES_PATH / "regression_residual_diagnostics.svg"

TARGET = "mag"
NUMERIC_FEATURES = [
    "depth",
    "latitude",
    "longitude",
    "nst",
    "gap",
    "rms",
    "month_sin",
    "month_cos",
    "hour_sin",
    "hour_cos",
]
SIMPLE_FEATURES = ["depth"]
MULTIPLE_NUMERIC_FEATURES = ["depth", "latitude", "longitude", "nst", "gap", "rms"]
MULTIPLE_CATEGORICAL_FEATURES = ["RegionGroup", "type", "net"]
TRAIN_YEAR = 2024
TEST_YEAR = 2025
RANDOM_STATE = 42


class AnalysisError(Exception):
    """Raised when the source dataset cannot be used safely."""


def load_dataset(path: Path) -> pd.DataFrame:
    if not path.is_file():
        raise AnalysisError(f"Cleaned dataset not found: {path}")

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            columns = reader.fieldnames or []
            if not columns or len(columns) != len(set(columns)):
                raise AnalysisError("CSV has a missing or duplicate header.")
            required = {
                "time",
                "latitude",
                "longitude",
                "depth",
                "mag",
                "nst",
                "gap",
                "rms",
                "RegionGroup",
                "type",
                "net",
            }
            missing = required.difference(columns)
            if missing:
                raise AnalysisError(
                    "Regression input is missing required columns: "
                    + ", ".join(sorted(missing))
                )
            rows = []
            for row_number, row in enumerate(reader, start=2):
                if None in row:
                    raise AnalysisError(
                        f"CSV row {row_number} has more fields than its header."
                    )
                if any(value is None for value in row.values()):
                    raise AnalysisError(
                        f"CSV row {row_number} has fewer fields than its header."
                    )
                rows.append(row)
            frame = pd.DataFrame(rows)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise AnalysisError(f"Could not read cleaned CSV: {error}") from error

    if frame.empty:
        raise AnalysisError("Cleaned CSV contains no data rows.")

    for column in (
        "latitude",
        "longitude",
        "depth",
        "nst",
        "gap",
        "rms",
        TARGET,
    ):
        original = frame[column]
        numeric = pd.to_numeric(original, errors="coerce")
        malformed = (
            original.notna()
            & original.astype(str).str.strip().ne("")
            & numeric.isna()
        )
        if malformed.any():
            raise AnalysisError(
                f"Feature {column!r} contains malformed nonblank values."
            )
        frame[column] = numeric
    frame["event_time_utc"] = pd.to_datetime(
        frame["time"], errors="coerce", utc=True
    )

    invalid_rows = (
        frame[["latitude", "longitude", "depth", TARGET, "event_time_utc"]]
        .isna()
        .any(axis=1)
    )
    if invalid_rows.any():
        raise AnalysisError(
            f"{int(invalid_rows.sum())} rows have a missing/invalid required "
            "model input or target; refusing silent row removal."
        )
    if not np.isfinite(
        frame[["latitude", "longitude", "depth", TARGET]].to_numpy()
    ).all():
        raise AnalysisError("A required numeric input or target is not finite.")

    month = frame["event_time_utc"].dt.month
    hour = frame["event_time_utc"].dt.hour
    frame["month_sin"] = np.sin(2 * np.pi * (month - 1) / 12)
    frame["month_cos"] = np.cos(2 * np.pi * (month - 1) / 12)
    frame["hour_sin"] = np.sin(2 * np.pi * hour / 24)
    frame["hour_cos"] = np.cos(2 * np.pi * hour / 24)
    frame["event_year_utc"] = frame["event_time_utc"].dt.year

    for column in MULTIPLE_CATEGORICAL_FEATURES:
        frame[column] = frame[column].fillna("").astype(str).str.strip()
        if frame[column].eq("").any():
            raise AnalysisError(
                f"Feature {column!r} contains blank categories; refusing "
                "silent row removal."
            )

    return frame


def build_preprocessor(
    numeric_features: list[str],
    categorical_features: list[str],
    scale_numeric: bool,
) -> ColumnTransformer:
    numeric_steps: list[tuple[str, Any]] = [
        ("imputer", SimpleImputer(strategy="median")),
    ]
    if scale_numeric:
        numeric_steps.append(("scaler", StandardScaler()))

    numeric_pipeline = Pipeline(numeric_steps)
    categorical_pipeline = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    return ColumnTransformer(
        [
            ("numeric", numeric_pipeline, numeric_features),
            ("categorical", categorical_pipeline, categorical_features),
        ],
        remainder="drop",
    )


def evaluate_model(
    name: str,
    estimator: Any,
    x_train: pd.DataFrame,
    y_train: pd.Series,
    x_test: pd.DataFrame,
    y_test: pd.Series,
) -> tuple[dict[str, Any], np.ndarray, Any | None]:
    estimator.fit(x_train, y_train)
    predictions = np.asarray(estimator.predict(x_test), dtype=float)
    result = {
        "name": name,
        "mae": float(mean_absolute_error(y_test, predictions)),
        "mse": float(mean_squared_error(y_test, predictions)),
        "rmse": float(math.sqrt(mean_squared_error(y_test, predictions))),
        "r2": float(r2_score(y_test, predictions)),
    }

    feature_importance: Any | None = None
    coefficients: Any | None = None
    if isinstance(estimator, Pipeline) and "regressor" in estimator.named_steps:
        regressor = estimator.named_steps["regressor"]
        transformer = estimator.named_steps["preprocessor"]
        names = transformer.get_feature_names_out()
        if hasattr(regressor, "coef_"):
            coefficients = [
                {"feature": str(feature), "coefficient": float(coefficient)}
                for feature, coefficient in zip(names, regressor.coef_)
            ]
            coefficients.sort(
                key=lambda row: abs(row["coefficient"]), reverse=True
            )
        if hasattr(regressor, "feature_importances_"):
            feature_importance = [
                {"feature": str(feature), "importance": float(importance)}
                for feature, importance in zip(
                    names, regressor.feature_importances_
                )
            ]
            feature_importance.sort(
                key=lambda row: row["importance"], reverse=True
            )
    result["coefficients"] = coefficients
    return result, predictions, feature_importance


def save_diagnostic_plot(
    actual: pd.Series, predicted: np.ndarray, model_name: str
) -> None:
    FIGURES_PATH.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(RANDOM_STATE)
    indices = np.arange(len(actual))
    if len(indices) > 4000:
        indices = np.sort(rng.choice(indices, size=4000, replace=False))

    actual_values = actual.to_numpy(dtype=float)[indices]
    predicted_values = predicted[indices]
    low = min(float(actual.min()), float(predicted_values.min()))
    high = max(float(actual.max()), float(predicted_values.max()))

    figure, axis = plt.subplots(figsize=(8, 6), constrained_layout=True)
    axis.scatter(
        actual_values,
        predicted_values,
        alpha=0.28,
        s=14,
        color="#1976a5",
        edgecolors="none",
    )
    axis.plot([low, high], [low, high], linestyle="--", color="#c44e52")
    axis.set(
        title=f"Actual vs predicted magnitude — {model_name}",
        xlabel="Actual catalog magnitude",
        ylabel="Predicted catalog magnitude",
    )
    axis.grid(alpha=0.2)
    figure.savefig(PLOT_PATH, format="svg")
    plt.close(figure)


def calculate_diagnostics(
    actual: pd.Series, predicted: np.ndarray
) -> dict[str, Any]:
    residuals = actual.to_numpy(dtype=float) - predicted
    fitted = predicted.astype(float)
    residual_std = float(residuals.std(ddof=1))
    outlier_threshold = 3.0 * residual_std
    if len(residuals) >= 2:
        residual_fitted_correlation = float(
            np.corrcoef(fitted, np.abs(residuals))[0, 1]
        )
    else:
        residual_fitted_correlation = None
    bins = pd.qcut(
        pd.Series(fitted),
        q=min(10, len(fitted)),
        duplicates="drop",
    )
    grouped = pd.DataFrame(
        {"fitted": fitted, "residual": residuals, "bin": bins}
    ).groupby("bin", observed=True)
    residual_variance_by_fitted_bin = [
        {
            "fitted_bin": str(interval),
            "count": int(group["residual"].size),
            "residual_variance": float(group["residual"].var(ddof=1))
            if group["residual"].size > 1
            else 0.0,
        }
        for interval, group in grouped
    ]
    return {
        "residual_mean": float(residuals.mean()),
        "residual_std": residual_std,
        "outlier_threshold_abs_residual": outlier_threshold,
        "outlier_count_abs_residual_over_3sd": int(
            np.sum(np.abs(residuals) > outlier_threshold)
        ),
        "residual_fitted_abs_correlation": residual_fitted_correlation,
        "residual_variance_by_fitted_bin": residual_variance_by_fitted_bin,
        "interpretation": (
            "A nonzero association between fitted magnitude and absolute "
            "residuals, or changing residual variance across fitted bins, "
            "can indicate heteroscedasticity; this diagnostic is descriptive."
        ),
    }


def calculate_vif(frame: pd.DataFrame) -> list[dict[str, Any]]:
    numeric = frame[MULTIPLE_NUMERIC_FEATURES].copy()
    numeric = numeric.fillna(numeric.median())
    values = numeric.to_numpy(dtype=float)
    results: list[dict[str, Any]] = []
    for index, feature in enumerate(MULTIPLE_NUMERIC_FEATURES):
        y = values[:, index]
        others = np.delete(values, index, axis=1)
        if others.shape[1] == 0:
            vif = 1.0
        else:
            model = LinearRegression().fit(others, y)
            r_squared = model.score(others, y)
            vif = float(1.0 / (1.0 - r_squared)) if r_squared < 1 else float("inf")
        results.append({"feature": feature, "vif": vif})
    return results


def save_residual_plot(
    actual: pd.Series, predicted: np.ndarray, diagnostics: dict[str, Any]
) -> None:
    residuals = actual.to_numpy(dtype=float) - predicted
    figure, axes = plt.subplots(1, 2, figsize=(13, 5), constrained_layout=True)
    axes[0].scatter(predicted, residuals, alpha=0.25, s=12, color="#3478a8")
    axes[0].axhline(0, color="#c44e52", linestyle="--")
    axes[0].set(
        title="Residuals vs fitted magnitude",
        xlabel="Fitted magnitude",
        ylabel="Residual (actual − fitted)",
    )
    axes[0].grid(alpha=0.2)
    bins = diagnostics["residual_variance_by_fitted_bin"]
    axes[1].plot(
        range(len(bins)),
        [item["residual_variance"] for item in bins],
        marker="o",
        color="#6a4c93",
    )
    axes[1].set(
        title="Residual variance by fitted-value bin",
        xlabel="Fitted-value bin (low to high)",
        ylabel="Residual variance",
    )
    axes[1].grid(alpha=0.2)
    figure.savefig(RESIDUAL_PLOT_PATH, format="svg")
    plt.close(figure)


def build_markdown_report(result: dict[str, Any]) -> str:
    baseline = next(
        model
        for model in result["models"]
        if model["name"] == "Training-mean baseline"
    )
    selected = next(
        model
        for model in result["models"]
        if model["name"] == result["selected_model"]
    )
    rmse_improvement = baseline["rmse"] - selected["rmse"]
    relative_rmse_improvement = (
        100 * rmse_improvement / baseline["rmse"] if baseline["rmse"] else 0.0
    )
    metric_lines = [
        "| Model | MAE | MSE | RMSE | R² |",
        "|---|---:|---:|---:|---:|",
    ]
    for model in result["models"]:
        metric_lines.append(
            f"| {model['name']} | {model['mae']:.4f} | "
            f"{model['mse']:.4f} | {model['rmse']:.4f} | "
            f"{model['r2']:.4f} |"
        )

    importance = result["feature_importance_top"]
    importance_lines = [
        f"- `{row['feature']}`: {row['importance']:.4f}"
        for row in importance[:10]
    ] or ["- No model-based feature importances were available."]
    event_type_lines = [
        f"- `{event_type}`: {count:,}"
        for event_type, count in sorted(result["event_type_counts"].items())
    ]
    coefficients = next(
        (
            model["coefficients"]
            for model in result["models"]
            if model["name"] == "Multiple linear regression"
        ),
        [],
    )
    coefficient_lines = [
        f"- `{row['feature']}`: {row['coefficient']:.6f}"
        for row in coefficients[:10]
    ] or ["- No linear-model coefficients were available."]
    vif_lines = [
        f"- `{row['feature']}`: {row['vif']:.3f}"
        for row in result["multicollinearity"]["vif"]
    ]

    return "\n".join(
        [
            "# Part G — Regression analysis",
            "",
            "## Objective and design",
            "",
            "This is a retrospective estimate of catalog-reported magnitude "
            "for events already present in the extracted USGS catalog. It is "
            "not an earthquake forecast or warning model.",
            "",
            f"- Input: `{result['dataset_path']}`",
            f"- Rows used: {result['rows_used']:,} of "
            f"{result['source_rows']:,}; no rows dropped.",
            f"- Target: `{TARGET}`.",
            f"- Training period: UTC {TRAIN_YEAR} "
            f"({result['train_rows']:,} events).",
            f"- Holdout period: UTC {TEST_YEAR} "
            f"({result['test_rows']:,} events).",
            "- Source event types:",
            *event_type_lines,
            f"- Input features: {', '.join(f'`{name}`' for name in result['features'])}.",
            "- Excluded target-derived fields include `MagnitudeBand`, "
            "`IsStrongEvent`, `IsSignificantEvent`, and `mag`; `magType` is "
            "also excluded because it describes the catalog measurement method.",
            "",
            "## Model comparison on the 2025 holdout",
            "",
            *metric_lines,
            "",
            f"Selected model by lowest holdout RMSE: "
            f"**{result['selected_model']}**.",
            "",
            f"Its RMSE is {selected['rmse']:.4f} versus "
            f"{baseline['rmse']:.4f} for the training-mean baseline "
            f"(a {rmse_improvement:.4f}, or "
            f"{relative_rmse_improvement:.2f}%, reduction). This is a "
            "modest improvement; the selected model's R² is "
            f"{selected['r2']:.4f}.",
            "",
            "MAE and RMSE are in magnitude units; MSE is in squared-magnitude "
            "units. Lower is better. R² compares "
            "the model with the test-set mean baseline; larger is better, and "
            "a negative value means worse than predicting that mean.",
            "",
            "## Regression coefficients",
            "",
            "The Multiple Linear Regression coefficients are conditional "
            "associations after one-hot encoding. Numeric coefficients describe "
            "the expected magnitude-unit change for a one-unit increase while "
            "holding the other encoded features constant; they are not causal "
            "effects.",
            *coefficient_lines,
            "",
            "## Residuals, multicollinearity, and assumptions",
            "",
            f"- Multiple-model residual mean: "
            f"{result['diagnostics']['residual_mean']:.6f}; residual standard "
            f"deviation: {result['diagnostics']['residual_std']:.6f}.",
            f"- Exploratory residual outlier count using "
            f"|residual| > 3 standard deviations: "
            f"{result['diagnostics']['outlier_count_abs_residual_over_3sd']:,} "
            f"(threshold {result['diagnostics']['outlier_threshold_abs_residual']:.4f}); "
            "records were not removed.",
            f"- Correlation between fitted values and absolute residuals: "
            f"{result['diagnostics']['residual_fitted_abs_correlation']:.4f}. "
            "This is a descriptive heteroscedasticity signal, not a formal "
            "hypothesis test.",
            "- Numeric variance inflation factors (VIF):",
            *vif_lines,
            "- Inspect the residual diagnostic plot for non-random patterns, "
            "changing spread, and outliers. This observational catalog does "
            "not establish normal errors or causality.",
            "",
            "## Feature engineering and leakage controls",
            "",
            "- The simple model uses raw depth. The multiple experiment uses "
            "numeric catalog descriptors plus one-hot encoded `RegionGroup`, "
            "`type`, and `net`; missing `nst`, `gap`, and `rms` values are "
            "median-imputed inside the fitted training pipeline.",
            "- No preprocessing is fitted on the test period. The chronological "
            "2024 train / 2025 holdout design avoids random future-to-past "
            "mixing.",
            "- `nst`, `gap`, and `rms` are post-detection catalog quality "
            "descriptors. Their use is acceptable for retrospective estimation "
            "but not for a real-time pre-event forecast.",
            "- Differences between training and holdout performance should be "
            "interpreted cautiously as possible overfitting or distribution "
            "shift; the two-year sample is not enough to establish durable "
            "generalization.",
            "",
            "## Random Forest feature importance",
            "",
            *importance_lines,
            "",
            "Importance indicates how the fitted Random Forest used encoded "
            "features in this experiment. It does not show causation or "
            "geophysical importance.",
            "",
            "## Interpretation and limitations",
            "",
            "- The source contains only events with magnitude at least 4.5. "
            "Performance applies to this truncated sample and must not be "
            "generalized to smaller events.",
            "- There are only two calendar years. Holding out 2025 is more "
            "realistic than a random split, but it does not establish "
            "performance on future catalogs, regions, or time periods.",
            "- Latitude, longitude, depth, event type, network, and event "
            "timing describe cataloged events. They are not a validated "
            "pre-event warning feature set; they may only be known during or "
            "after event detection and review.",
            "- Magnitude is an instrument/catalog estimate. This model cannot "
            "infer damage, hazard, or future earthquake occurrence.",
            "- Event type is included as a categorical predictor. Rare event "
            "types have little representation, so their individual model "
            "behavior cannot be assessed reliably from this sample.",
            "",
            "## Reproducibility",
            "",
            f"- Generated UTC: `{result['generated_at_utc']}`",
            f"- Python: `{result['python_version']}`; scikit-learn: "
            f"`{result['scikit_learn_version']}`; pandas: "
            f"`{result['pandas_version']}`.",
            f"- Diagnostic plot: `reports/figures/"
            f"{Path(result['plot_path']).name}`.",
            f"- Residual diagnostics: `reports/figures/"
            f"{Path(result['residual_plot_path']).name}`.",
            "- Run from the project root: "
            "`.\\.venv\\Scripts\\python.exe src\\regression_analysis.py`.",
            "",
        ]
    )


def main() -> int:
    try:
        frame = load_dataset(DATA_PATH)
        unexpected_years = set(frame["event_year_utc"].unique()) - {
            TRAIN_YEAR,
            TEST_YEAR,
        }
        if unexpected_years:
            years = ", ".join(str(year) for year in sorted(unexpected_years))
            raise AnalysisError(
                f"Found UTC years outside the expected 2024–2025 range: {years}"
            )
        train_mask = frame["event_year_utc"].eq(TRAIN_YEAR)
        test_mask = frame["event_year_utc"].eq(TEST_YEAR)
        if not train_mask.any() or not test_mask.any():
            raise AnalysisError(
                f"Expected nonempty {TRAIN_YEAR} training and "
                f"{TEST_YEAR} holdout periods."
            )

        features = MULTIPLE_NUMERIC_FEATURES + MULTIPLE_CATEGORICAL_FEATURES
        x_train = frame.loc[train_mask, features]
        x_test = frame.loc[test_mask, features]
        y_train = frame.loc[train_mask, TARGET].astype(float)
        y_test = frame.loc[test_mask, TARGET].astype(float)

        candidates: list[tuple[str, Any]] = [
            (
                "Training-mean baseline",
                DummyRegressor(strategy="mean"),
            ),
            (
                "Simple linear regression",
                Pipeline(
                    [
                        (
                            "preprocessor",
                            build_preprocessor(SIMPLE_FEATURES, [], scale_numeric=False),
                        ),
                        ("regressor", LinearRegression()),
                    ]
                ),
            ),
            (
                "Multiple linear regression",
                Pipeline(
                    [
                        (
                            "preprocessor",
                            build_preprocessor(
                                MULTIPLE_NUMERIC_FEATURES,
                                MULTIPLE_CATEGORICAL_FEATURES,
                                scale_numeric=False,
                            ),
                        ),
                        ("regressor", LinearRegression()),
                    ]
                ),
            ),
            (
                "Ridge regression",
                Pipeline(
                    [
                        (
                            "preprocessor",
                            build_preprocessor(
                                MULTIPLE_NUMERIC_FEATURES,
                                MULTIPLE_CATEGORICAL_FEATURES,
                                scale_numeric=True,
                            ),
                        ),
                        ("regressor", Ridge(alpha=10.0)),
                    ]
                ),
            ),
            (
                "Random Forest",
                Pipeline(
                    [
                        (
                            "preprocessor",
                            build_preprocessor(
                                MULTIPLE_NUMERIC_FEATURES,
                                MULTIPLE_CATEGORICAL_FEATURES,
                                scale_numeric=False,
                            ),
                        ),
                        (
                            "regressor",
                            RandomForestRegressor(
                                n_estimators=300,
                                min_samples_leaf=5,
                                random_state=RANDOM_STATE,
                                n_jobs=-1,
                            ),
                        ),
                    ]
                ),
            ),
        ]

        model_results: list[dict[str, Any]] = []
        predictions_by_name: dict[str, np.ndarray] = {}
        feature_importance: list[dict[str, Any]] = []
        for name, estimator in candidates:
            metrics, predictions, importance = evaluate_model(
                name, estimator, x_train, y_train, x_test, y_test
            )
            model_results.append(metrics)
            predictions_by_name[name] = predictions
            if importance is not None:
                feature_importance = importance

        selected = min(model_results, key=lambda row: row["rmse"])
        selected_name = selected["name"]
        multiple_predictions = predictions_by_name["Multiple linear regression"]
        diagnostics = calculate_diagnostics(y_test, multiple_predictions)
        save_residual_plot(y_test, multiple_predictions, diagnostics)
        save_diagnostic_plot(
            y_test, predictions_by_name[selected_name], selected_name
        )

        result: dict[str, Any] = {
            "analysis": "retrospective catalog magnitude estimation",
            "dataset_path": str(DATA_PATH.relative_to(PROJECT_ROOT)),
            "source_rows": int(len(frame)),
            "rows_used": int(len(frame)),
            "train_year_utc": TRAIN_YEAR,
            "test_year_utc": TEST_YEAR,
            "train_rows": int(train_mask.sum()),
            "test_rows": int(test_mask.sum()),
            "target": TARGET,
            "features": features,
            "excluded_fields": [
                "id",
                "magType",
                "magError",
                "magNst",
                "MagnitudeBand",
                "IsStrongEvent",
                "IsSignificantEvent",
                "Year",
                "updated",
                "month_sin",
                "month_cos",
                "hour_sin",
                "hour_cos",
            ],
            "target_minimum": float(frame[TARGET].min()),
            "target_maximum": float(frame[TARGET].max()),
            "target_test_mean": float(y_test.mean()),
            "event_type_counts": {
                str(event_type): int(count)
                for event_type, count in frame["type"].value_counts().items()
            },
            "models": model_results,
            "selected_model": selected_name,
            "feature_importance_top": feature_importance[:10],
            "plot_path": str(PLOT_PATH.relative_to(PROJECT_ROOT)),
            "residual_plot_path": str(RESIDUAL_PLOT_PATH.relative_to(PROJECT_ROOT)),
            "diagnostics": diagnostics,
            "multicollinearity": {"vif": calculate_vif(frame.loc[train_mask])},
            "simple_regression_predictor": SIMPLE_FEATURES,
            "catalog_quality_predictors": ["nst", "gap", "rms"],
            "python_version": sys.version.split()[0],
            "scikit_learn_version": sklearn.__version__,
            "pandas_version": pd.__version__,
            "numpy_version": np.__version__,
            "generated_at_utc": datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
            "limitations": [
                "The source catalog is truncated to magnitude >= 4.5.",
                "Only 2024 is used for training and 2025 for temporal holdout.",
                "Inputs describe cataloged events and are not a validated "
                "pre-event earthquake forecasting feature set.",
                "Magnitude estimates do not represent damage, hazard, or "
                "future earthquake occurrence.",
                "Results are descriptive model evaluation, not causal findings.",
            ],
        }

        REPORTS_PATH.mkdir(parents=True, exist_ok=True)
        JSON_REPORT_PATH.write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        MARKDOWN_REPORT_PATH.write_text(
            build_markdown_report(result), encoding="utf-8", newline="\n"
        )

    except (AnalysisError, OSError, ValueError, TypeError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print("Regression analysis completed.")
    print(f"Dataset: {DATA_PATH}")
    print(
        f"Rows: {result['rows_used']:,}; train {TRAIN_YEAR}: "
        f"{result['train_rows']:,}; test {TEST_YEAR}: {result['test_rows']:,}"
    )
    print(f"Target: {TARGET}; features: {', '.join(features)}")
    for model in model_results:
        print(
            f"{model['name']}: MAE={model['mae']:.4f}, "
            f"MSE={model['mse']:.4f}, RMSE={model['rmse']:.4f}, "
            f"R2={model['r2']:.4f}"
        )
    print(f"Selected model by RMSE: {selected_name}")
    print(f"Markdown report: {MARKDOWN_REPORT_PATH}")
    print(f"JSON report: {JSON_REPORT_PATH}")
    print(f"Diagnostic plot: {PLOT_PATH}")
    print(f"Residual diagnostics: {RESIDUAL_PLOT_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
