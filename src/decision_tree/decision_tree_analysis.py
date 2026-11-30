"""Classify recorded catalog events by their cleaned magnitude category.

Preprocessing is fitted inside cross-validation folds. The cleaned input is
read-only, and all artifacts are written to Part I-specific output folders.
"""

from __future__ import annotations

import csv
import json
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
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder
from sklearn.tree import DecisionTreeClassifier, plot_tree


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "usgs_earthquakes_cleaned.csv"
REPORT_DIR = PROJECT_ROOT / "reports" / "decision_tree"
MODEL_DIR = PROJECT_ROOT / "models" / "decision_tree"
METRICS_PATH = REPORT_DIR / "decision_tree_metrics.json"
SUMMARY_PATH = REPORT_DIR / "decision_tree_summary.md"
CONFUSION_PATH = REPORT_DIR / "confusion_matrix.png"
IMPORTANCE_PATH = REPORT_DIR / "feature_importance.png"
TREE_PATH = REPORT_DIR / "decision_tree_visualization.png"
MODEL_PATH = MODEL_DIR / "magnitude_band_decision_tree.joblib"
MODEL_METADATA_PATH = MODEL_DIR / "model_metadata.json"

TARGET = "MagnitudeBand"
NUMERIC_FEATURES = ["depth", "latitude", "longitude", "Month", "Hour"]
CATEGORICAL_FEATURES = ["type", "net", "RegionGroup", "DayNightBand"]
FEATURES = NUMERIC_FEATURES + CATEGORICAL_FEATURES
RANDOM_STATE = 42
TEST_SIZE = 0.20
CV_FOLDS = 5
EXPECTED_CLASSES = [
    "Light (4.5-<5.0)",
    "Moderate (5.0-<6.0)",
    "Strong (6.0-<7.0)",
    "Major (7.0-<8.0)",
    "Great (>=8.0)",
]


class AnalysisError(Exception):
    """Raised when the dataset or evaluation setup is invalid."""


def load_dataset(path: Path) -> tuple[pd.DataFrame, pd.Series, dict[str, Any]]:
    if not path.is_file():
        raise AnalysisError(f"Cleaned dataset not found: {path}")

    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            columns = reader.fieldnames or []
            if not columns or len(columns) != len(set(columns)):
                raise AnalysisError("CSV has a missing or duplicate header.")
            missing_columns = set(FEATURES + [TARGET]).difference(columns)
            if missing_columns:
                raise AnalysisError(
                    "CSV is missing required model columns: "
                    + ", ".join(sorted(missing_columns))
                )
            row_count = 0
            for row_number, row in enumerate(reader, start=2):
                row_count += 1
                if None in row or any(value is None for value in row.values()):
                    raise AnalysisError(
                        f"CSV row {row_number} does not match the header width."
                    )
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise AnalysisError(f"Could not validate cleaned CSV: {error}") from error

    try:
        frame = pd.read_csv(path, encoding="utf-8-sig")
    except (OSError, UnicodeDecodeError, pd.errors.ParserError) as error:
        raise AnalysisError(f"Could not parse cleaned CSV: {error}") from error
    if frame.empty or len(frame) != row_count:
        raise AnalysisError(
            f"CSV row-count validation failed (parsed {len(frame)}, "
            f"validated {row_count})."
        )

    target_values = frame[TARGET].astype("string").str.strip()
    if target_values.isna().any() or target_values.eq("").any():
        raise AnalysisError("Target MagnitudeBand contains missing values.")
    observed_classes = set(target_values.unique())
    unknown_classes = observed_classes.difference(EXPECTED_CLASSES)
    if unknown_classes:
        raise AnalysisError(
            "MagnitudeBand contains unexpected values: "
            + ", ".join(sorted(unknown_classes))
        )

    x = frame[FEATURES].copy()
    for column in NUMERIC_FEATURES:
        original = x[column]
        numeric = pd.to_numeric(original, errors="coerce")
        malformed = original.notna() & original.astype(str).str.strip().ne("")
        malformed &= numeric.isna()
        if malformed.any():
            raise AnalysisError(
                f"Feature {column!r} contains "
                f"{int(malformed.sum())} malformed nonblank values."
            )
        if np.isinf(numeric.dropna().to_numpy(dtype=float)).any():
            raise AnalysisError(f"Feature {column!r} contains infinite values.")
        x[column] = numeric

    missing_features: dict[str, int] = {}
    for column in CATEGORICAL_FEATURES:
        values = x[column].astype("string").str.strip()
        values = values.mask(values.eq(""), pd.NA)
        x[column] = values
        missing_features[column] = int(values.isna().sum())
    for column in NUMERIC_FEATURES:
        missing_features[column] = int(x[column].isna().sum())

    y = target_values.astype(str).rename(TARGET)
    return x, y, {
        "rows": int(len(frame)),
        "missing_feature_values": missing_features,
        "class_distribution": {
            label: int(count)
            for label, count in y.value_counts().reindex(
                EXPECTED_CLASSES, fill_value=0
            ).items()
        },
        "columns_present": columns,
    }


def stratified_split(
    x: pd.DataFrame, y: pd.Series
) -> tuple[pd.DataFrame, pd.DataFrame, pd.Series, pd.Series, list[str]]:
    counts = y.value_counts()
    singleton_classes = sorted(counts[counts < 2].index.tolist())
    stratifiable_indices = y.index[~y.isin(singleton_classes)]
    singleton_indices = y.index[y.isin(singleton_classes)]

    if stratifiable_indices.empty:
        raise AnalysisError("No classes have enough rows for a stratified split.")
    eligible_counts = y.loc[stratifiable_indices].value_counts()
    if (eligible_counts < 2).any():
        raise AnalysisError("At least one stratified class has fewer than 2 rows.")
    test_count = int(np.ceil(len(stratifiable_indices) * TEST_SIZE))
    if test_count < len(eligible_counts):
        raise AnalysisError(
            "Test split is too small to include every class with at least "
            "two examples."
        )

    train_common, test_indices = train_test_split(
        stratifiable_indices.to_numpy(),
        test_size=TEST_SIZE,
        random_state=RANDOM_STATE,
        stratify=y.loc[stratifiable_indices],
    )
    train_indices = np.concatenate(
        [train_common, singleton_indices.to_numpy()]
    )
    return (
        x.loc[train_indices].copy(),
        x.loc[test_indices].copy(),
        y.loc[train_indices].copy(),
        y.loc[test_indices].copy(),
        singleton_classes,
    )


def build_pipeline() -> Pipeline:
    numeric = Pipeline(
        [("imputer", SimpleImputer(strategy="median"))]
    )
    categorical = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("onehot", OneHotEncoder(handle_unknown="ignore")),
        ]
    )
    preprocessor = ColumnTransformer(
        [
            ("numeric", numeric, NUMERIC_FEATURES),
            ("categorical", categorical, CATEGORICAL_FEATURES),
        ],
        remainder="drop",
    )
    return Pipeline(
        [
            ("preprocessor", preprocessor),
            (
                "classifier",
                DecisionTreeClassifier(random_state=RANDOM_STATE),
            ),
        ]
    )


def grouped_feature_importance(
    model: Pipeline,
) -> tuple[list[dict[str, Any]], list[tuple[str, float]]]:
    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]
    transformed_names = preprocessor.get_feature_names_out()
    grouped = {feature: 0.0 for feature in FEATURES}
    for transformed_name, importance in zip(
        transformed_names, classifier.feature_importances_
    ):
        for feature in FEATURES:
            if transformed_name == f"numeric__{feature}" or transformed_name.startswith(
                f"categorical__{feature}_"
            ):
                grouped[feature] += float(importance)
                break

    sorted_grouped = sorted(
        grouped.items(), key=lambda item: (-item[1], item[0])
    )
    encoded = [
        {"feature": str(name), "importance": float(value)}
        for name, value in zip(
            transformed_names, classifier.feature_importances_
        )
    ]
    encoded.sort(key=lambda row: (-row["importance"], row["feature"]))
    return encoded, sorted_grouped


def save_plots(
    y_test: pd.Series,
    predictions: np.ndarray,
    labels: list[str],
    model: Pipeline,
    grouped_importance: list[tuple[str, float]],
) -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    matrix = confusion_matrix(y_test, predictions, labels=labels)
    figure, axis = plt.subplots(figsize=(10, 8), constrained_layout=True)
    image = axis.imshow(matrix, interpolation="nearest", cmap="Blues")
    figure.colorbar(image, ax=axis, label="Number of catalog events")
    axis.set(
        title="MagnitudeBand classification — stratified holdout",
        xlabel="Predicted category",
        ylabel="Actual category",
    )
    axis.set_xticks(range(len(labels)), labels=labels, rotation=35, ha="right")
    axis.set_yticks(range(len(labels)), labels=labels)
    threshold = matrix.max() / 2 if matrix.size else 0
    for row in range(matrix.shape[0]):
        for column in range(matrix.shape[1]):
            axis.text(
                column,
                row,
                f"{matrix[row, column]:,}",
                ha="center",
                va="center",
                color="white" if matrix[row, column] > threshold else "black",
            )
    figure.savefig(CONFUSION_PATH, dpi=170)
    plt.close(figure)

    names, values = zip(*grouped_importance)
    order = np.argsort(values)
    figure, axis = plt.subplots(figsize=(9, 6), constrained_layout=True)
    axis.barh(
        [names[index] for index in order],
        [values[index] for index in order],
        color="#3478a8",
    )
    axis.set(
        title="Decision tree feature importance (grouped by input field)",
        xlabel="Total impurity-based importance",
        ylabel="Input feature",
    )
    figure.savefig(IMPORTANCE_PATH, dpi=170)
    plt.close(figure)

    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]
    transformed_names = preprocessor.get_feature_names_out()
    figure, axis = plt.subplots(figsize=(24, 14), constrained_layout=True)
    plot_tree(
        classifier,
        feature_names=[str(name) for name in transformed_names],
        class_names=[str(name) for name in classifier.classes_],
        filled=True,
        rounded=True,
        impurity=False,
        proportion=True,
        max_depth=3,
        fontsize=8,
        ax=axis,
    )
    axis.set_title("Selected decision tree (first four levels)")
    figure.savefig(TREE_PATH, dpi=170)
    plt.close(figure)


def make_summary(metrics: dict[str, Any]) -> str:
    class_lines = [
        "| MagnitudeBand | All rows | Train | Test | Test share |",
        "|---|---:|---:|---:|---:|",
    ]
    total_test = metrics["split"]["test_rows"]
    for label in EXPECTED_CLASSES:
        test_count = metrics["split"]["test_class_distribution"][label]
        test_share = test_count / total_test if total_test else 0.0
        class_lines.append(
            f"| {label} | {metrics['class_distribution'][label]:,} | "
            f"{metrics['split']['train_class_distribution'][label]:,} | "
            f"{test_count:,} | {test_share:.2%} |"
        )

    report_lines = [
        "| Class | Precision | Recall | F1 | Support |",
        "|---|---:|---:|---:|---:|",
    ]
    for label in EXPECTED_CLASSES:
        result = metrics["evaluation"]["classification_report"][label]
        report_lines.append(
            f"| {label} | {result['precision']:.4f} | "
            f"{result['recall']:.4f} | {result['f1-score']:.4f} | "
            f"{int(result['support']):,} |"
        )

    top_features = metrics["feature_importance"][:5]
    importance_lines = [
        f"- `{item['feature']}`: {item['importance']:.4f}"
        for item in top_features
    ]
    singleton_note = (
        "The singleton class(es) "
        + ", ".join(f"`{label}`" for label in metrics["singleton_classes"])
        + " were retained in training because it is impossible to place a "
        "one-record class in both sides of a stratified train/test split. "
        "They have zero holdout support and cannot be evaluated on this test set."
        if metrics["singleton_classes"]
        else "All observed classes had enough rows for the stratified split."
    )

    return "\n".join(
        [
            "# Part I — Decision tree classification",
            "",
            "## Objective and feature design",
            "",
            "A DecisionTreeClassifier assigns a cleaned catalog event to its "
            "`MagnitudeBand` category. It classifies recorded catalog events; "
            "it does **not** predict future earthquakes.",
            "",
            "- Target: `MagnitudeBand`.",
            "- Predictors: "
            + ", ".join(f"`{feature}`" for feature in FEATURES)
            + ".",
            "- Excluded: `mag`, the target itself, `IsStrongEvent`, "
            "`IsSignificantEvent`, `MagnitudeBand` as a predictor, and all "
            "other fields not explicitly listed above.",
            "- Numeric missing values use median imputation; categorical "
            "missing values use most-frequent imputation. Both are fitted "
            "inside the training pipeline. One-hot encoding ignores "
            "unseen categories at prediction time.",
            "",
            "## Class distribution and split",
            "",
            *class_lines,
            "",
            f"Split: {metrics['split']['train_rows']:,} train / "
            f"{metrics['split']['test_rows']:,} test "
            f"({TEST_SIZE:.0%} holdout for stratifiable classes), random "
            f"seed {RANDOM_STATE}.",
            singleton_note,
            "",
            "The largest-to-smallest nonzero class count ratio is "
            f"{metrics['imbalance']['largest_to_smallest_class_ratio']:.1f}:1. "
            "The class distribution is severely imbalanced; aggregate accuracy "
            "can therefore hide poor recognition of rare categories.",
            "",
            "## Hyperparameter tuning and holdout results",
            "",
            f"Grid search used {CV_FOLDS}-fold stratified cross-validation on "
            "training rows from classes with enough observations for every "
            "fold. The preprocessing pipeline was refit within each fold; "
            "the holdout set was not used for tuning.",
            "",
            f"- Best cross-validation macro F1: "
            f"{metrics['tuning']['best_cv_macro_f1']:.4f}.",
            f"- Selected parameters: `{json.dumps(metrics['tuning']['best_params'], sort_keys=True)}`.",
            f"- Holdout accuracy: {metrics['evaluation']['accuracy']:.4f}.",
            f"- Holdout macro precision / recall / F1: "
            f"{metrics['evaluation']['macro_precision']:.4f} / "
            f"{metrics['evaluation']['macro_recall']:.4f} / "
            f"{metrics['evaluation']['macro_f1']:.4f}.",
            f"- Holdout weighted precision / recall / F1: "
            f"{metrics['evaluation']['weighted_precision']:.4f} / "
            f"{metrics['evaluation']['weighted_recall']:.4f} / "
            f"{metrics['evaluation']['weighted_f1']:.4f}.",
            "",
            "### Class-wise results",
            "",
            *report_lines,
            "",
            "### Confusion matrix",
            "",
            "Rows are actual classes and columns are predicted classes, in the "
            "class order shown in the distribution table. The image includes "
            "all known target classes, including classes with zero holdout "
            "support.",
            "",
            "## Feature importance",
            "",
            *importance_lines,
            "",
            "Importances are impurity-based and summed across one-hot columns "
            "back to each original input field. They describe this fitted tree "
            "and do not establish causal or geophysical importance.",
            "",
            "## Limitations",
            "",
            "- This models magnitude categories for cataloged events, not "
            "earthquake occurrence, future magnitude, warning, or hazard.",
            "- The input catalog includes only events with magnitude at least "
            "4.5 from 2024–2025; generalization beyond that selected sample is "
            "not established.",
            "- Magnitude categories are project-defined bins. A category "
            "boundary can change the label even for nearby magnitudes.",
            "- Class imbalance is extreme, and the `Great` class has only one "
            "record; its class-wise holdout performance is unavailable.",
            "- Location, depth, time, network, and event type are attributes of "
            "already recorded events, not validated pre-event predictors.",
            "- Decision trees can overfit, and impurity-based feature "
            "importance can favor features with many possible split points.",
            "",
            "## Reproducibility and files",
            "",
            "- Run: `\\.venv\\Scripts\\python.exe src\\decision_tree\\decision_tree_analysis.py`.",
            "- Metrics/report: `reports/decision_tree/`.",
            "- Trained pipeline: `models/decision_tree/magnitude_band_decision_tree.joblib`.",
            f"- Generated UTC: `{metrics['generated_at_utc']}`.",
            f"- Python {metrics['versions']['python']}; pandas "
            f"{metrics['versions']['pandas']}; scikit-learn "
            f"{metrics['versions']['scikit_learn']}.",
            "",
        ]
    )


def main() -> int:
    try:
        x, y, input_info = load_dataset(DATA_PATH)
        (
            x_train,
            x_test,
            y_train,
            y_test,
            singleton_classes,
        ) = stratified_split(x, y)

        cv_training_mask = ~y_train.isin(singleton_classes)
        x_cv = x_train.loc[cv_training_mask]
        y_cv = y_train.loc[cv_training_mask]
        cv_counts = y_cv.value_counts()
        if cv_counts.empty or (cv_counts < CV_FOLDS).any():
            raise AnalysisError(
                "Training data does not have enough examples per class for "
                f"{CV_FOLDS}-fold stratified tuning."
            )

        pipeline = build_pipeline()
        parameter_grid = {
            "classifier__criterion": ["gini", "entropy"],
            "classifier__max_depth": [4, 8, 12, None],
            "classifier__min_samples_leaf": [5, 15, 30],
            "classifier__class_weight": [None, "balanced"],
        }
        cv = StratifiedKFold(
            n_splits=CV_FOLDS, shuffle=True, random_state=RANDOM_STATE
        )
        search = GridSearchCV(
            estimator=pipeline,
            param_grid=parameter_grid,
            scoring="f1_macro",
            cv=cv,
            n_jobs=-1,
            refit=True,
            return_train_score=False,
            error_score="raise",
        )
        search.fit(x_cv, y_cv)
        best_model: Pipeline = search.best_estimator_
        best_model.fit(x_train, y_train)
        predictions = best_model.predict(x_test)

        labels = EXPECTED_CLASSES
        matrix = confusion_matrix(y_test, predictions, labels=labels)
        report = classification_report(
            y_test,
            predictions,
            labels=labels,
            target_names=labels,
            output_dict=True,
            zero_division=0,
        )
        encoded_importance, grouped_importance = grouped_feature_importance(
            best_model
        )
        save_plots(y_test, predictions, labels, best_model, grouped_importance)

        class_counts = y.value_counts().reindex(labels, fill_value=0)
        train_counts = y_train.value_counts().reindex(labels, fill_value=0)
        test_counts = y_test.value_counts().reindex(labels, fill_value=0)
        nonzero_counts = class_counts[class_counts > 0]
        metrics: dict[str, Any] = {
            "analysis": "MagnitudeBand classification for recorded catalog events",
            "dataset_path": str(DATA_PATH.relative_to(PROJECT_ROOT)),
            "rows": input_info["rows"],
            "target": TARGET,
            "features": FEATURES,
            "excluded_target_derived_or_unapproved_fields": [
                "mag",
                "MagnitudeBand as a predictor",
                "IsStrongEvent",
                "IsSignificantEvent",
                "all other fields not listed in features",
            ],
            "class_distribution": {
                label: int(class_counts[label]) for label in labels
            },
            "class_distribution_percent": {
                label: float(class_counts[label] / len(y) * 100)
                for label in labels
            },
            "imbalance": {
                "largest_class_count": int(nonzero_counts.max()),
                "smallest_nonzero_class_count": int(nonzero_counts.min()),
                "largest_to_smallest_class_ratio": float(
                    nonzero_counts.max() / nonzero_counts.min()
                ),
            },
            "missing_feature_values": input_info["missing_feature_values"],
            "singleton_classes": singleton_classes,
            "split": {
                "method": "stratified random train/test split for classes with >=2 records; singleton classes assigned to training",
                "test_fraction_for_stratifiable_rows": TEST_SIZE,
                "random_state": RANDOM_STATE,
                "train_rows": int(len(y_train)),
                "test_rows": int(len(y_test)),
                "train_class_distribution": {
                    label: int(train_counts[label]) for label in labels
                },
                "test_class_distribution": {
                    label: int(test_counts[label]) for label in labels
                },
            },
            "tuning": {
                "method": "GridSearchCV with stratified 5-fold CV on training rows excluding singleton classes",
                "cv_folds": CV_FOLDS,
                "scoring": "f1_macro",
                "best_cv_macro_f1": float(search.best_score_),
                "best_params": {
                    key.removeprefix("classifier__"): value
                    for key, value in search.best_params_.items()
                },
                "candidates": int(len(search.cv_results_["params"])),
            },
            "evaluation": {
                "accuracy": float(accuracy_score(y_test, predictions)),
                "macro_precision": float(
                    precision_score(
                        y_test,
                        predictions,
                        labels=labels,
                        average="macro",
                        zero_division=0,
                    )
                ),
                "macro_recall": float(
                    recall_score(
                        y_test,
                        predictions,
                        labels=labels,
                        average="macro",
                        zero_division=0,
                    )
                ),
                "macro_f1": float(
                    f1_score(
                        y_test,
                        predictions,
                        labels=labels,
                        average="macro",
                        zero_division=0,
                    )
                ),
                "weighted_precision": float(
                    precision_score(
                        y_test,
                        predictions,
                        labels=labels,
                        average="weighted",
                        zero_division=0,
                    )
                ),
                "weighted_recall": float(
                    recall_score(
                        y_test,
                        predictions,
                        labels=labels,
                        average="weighted",
                        zero_division=0,
                    )
                ),
                "weighted_f1": float(
                    f1_score(
                        y_test,
                        predictions,
                        labels=labels,
                        average="weighted",
                        zero_division=0,
                    )
                ),
                "confusion_matrix_labels": labels,
                "confusion_matrix": matrix.tolist(),
                "classification_report": report,
            },
            "feature_importance": [
                {"feature": name, "importance": float(value)}
                for name, value in grouped_importance
            ],
            "encoded_feature_importance_top_20": encoded_importance[:20],
            "versions": {
                "python": sys.version.split()[0],
                "pandas": pd.__version__,
                "numpy": np.__version__,
                "scikit_learn": sklearn.__version__,
            },
            "generated_at_utc": datetime.now(timezone.utc)
            .isoformat(timespec="seconds")
            .replace("+00:00", "Z"),
            "artifacts": {
                "model": str(MODEL_PATH.relative_to(PROJECT_ROOT)),
                "model_metadata": str(
                    MODEL_METADATA_PATH.relative_to(PROJECT_ROOT)
                ),
                "confusion_matrix": str(
                    CONFUSION_PATH.relative_to(PROJECT_ROOT)
                ),
                "feature_importance": str(
                    IMPORTANCE_PATH.relative_to(PROJECT_ROOT)
                ),
                "decision_tree_visualization": str(
                    TREE_PATH.relative_to(PROJECT_ROOT)
                ),
            },
            "limitations": [
                "Classifies recorded catalog events and does not predict future earthquakes.",
                "Catalog is restricted to magnitude >=4.5 events from 2024-2025.",
                "MagnitudeBand classes are project-defined and extremely imbalanced.",
                "The single Great class record cannot appear in both train and test.",
                "Model predictors describe already recorded events.",
            ],
        }

        REPORT_DIR.mkdir(parents=True, exist_ok=True)
        MODEL_DIR.mkdir(parents=True, exist_ok=True)
        import joblib

        joblib.dump(best_model, MODEL_PATH)
        MODEL_METADATA_PATH.write_text(
            json.dumps(
                {
                    "model_path": str(MODEL_PATH.relative_to(PROJECT_ROOT)),
                    "target": TARGET,
                    "features": FEATURES,
                    "classes": labels,
                    "random_state": RANDOM_STATE,
                    "best_params": metrics["tuning"]["best_params"],
                    "scikit_learn_version": sklearn.__version__,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        METRICS_PATH.write_text(
            json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        SUMMARY_PATH.write_text(
            make_summary(metrics), encoding="utf-8", newline="\n"
        )
    except (AnalysisError, OSError, ValueError, TypeError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print("Decision tree analysis completed.")
    print(f"Dataset rows: {input_info['rows']:,}")
    print(f"Train/test rows: {len(y_train):,}/{len(y_test):,}")
    print(f"Class distribution: {metrics['class_distribution']}")
    print(f"Singleton class(es) assigned to training: {singleton_classes}")
    print(f"Best CV macro F1: {search.best_score_:.4f}")
    print(f"Best parameters: {metrics['tuning']['best_params']}")
    print(
        f"Holdout accuracy={metrics['evaluation']['accuracy']:.4f}, "
        f"macro F1={metrics['evaluation']['macro_f1']:.4f}, "
        f"weighted F1={metrics['evaluation']['weighted_f1']:.4f}"
    )
    print(f"Summary: {SUMMARY_PATH}")
    print(f"Metrics: {METRICS_PATH}")
    print(f"Model: {MODEL_PATH}")
    print(f"Confusion matrix: {CONFUSION_PATH}")
    print(f"Feature importance: {IMPORTANCE_PATH}")
    print(f"Tree visualization: {TREE_PATH}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
