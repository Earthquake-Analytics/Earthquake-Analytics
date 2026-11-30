from __future__ import annotations

import json
import logging
import math
import warnings

import pandas as pd
import streamlit as st
from sklearn.tree import _tree

from dashboard.components.chrome import metric_row, page_header, section_heading
from dashboard.utils.data import PROJECT_ROOT, load_page_data, load_page_report


LOGGER = logging.getLogger(__name__)
MODEL_PATH = PROJECT_ROOT / "models" / "decision_tree" / "magnitude_band_decision_tree.joblib"
METADATA_PATH = PROJECT_ROOT / "models" / "decision_tree" / "model_metadata.json"
TREE_IMAGE_PATH = PROJECT_ROOT / "reports" / "decision_tree" / "decision_tree_visualization.png"


@st.cache_resource(show_spinner="Loading the saved project decision tree...")
def load_saved_model():
    if not MODEL_PATH.is_file():
        raise FileNotFoundError(f"Saved decision-tree model not found: {MODEL_PATH}")
    import joblib

    with warnings.catch_warnings(record=True) as captured:
        warnings.simplefilter("always")
        model = joblib.load(MODEL_PATH)
    version_warnings = [
        str(item.message)
        for item in captured
        if "version" in str(item.message).lower()
    ]
    return model, version_warnings


def _entropy(counts: list[float]) -> float:
    total = sum(counts)
    if total <= 0:
        return 0.0
    return -sum(
        (count / total) * math.log2(count / total)
        for count in counts
        if count > 0
    )


def _model_input(frame: pd.DataFrame, model) -> pd.DataFrame:
    features = list(model.feature_names_in_)
    row: dict[str, object] = {}
    numeric = {"depth", "latitude", "longitude", "Month", "Hour"}
    for feature in features:
        if feature in numeric:
            values = pd.to_numeric(frame[feature], errors="coerce").dropna()
            default = float(values.median()) if not values.empty else 0.0
            minimum = float(values.min()) if not values.empty else 0.0
            maximum = float(values.max()) if not values.empty else 1.0
            if feature in {"Month", "Hour"}:
                row[feature] = int(round(default))
            else:
                row[feature] = default
            row[f"__min_{feature}"] = minimum
            row[f"__max_{feature}"] = maximum
        else:
            values = frame[feature].dropna().astype(str).str.strip()
            values = values[values.ne("")]
            options = sorted(values.unique().tolist())
            row[feature] = options[0] if options else ""
            row[f"__options_{feature}"] = options
    return pd.DataFrame([row]).drop(
        columns=[column for column in row if column.startswith("__")]
    )


def _interactive_input(frame: pd.DataFrame, model) -> pd.DataFrame:
    defaults = _model_input(frame, model).iloc[0].to_dict()
    numeric = {"depth", "latitude", "longitude", "Month", "Hour"}
    columns = st.columns(3)
    result: dict[str, object] = {}
    for index, feature in enumerate(model.feature_names_in_):
        column = columns[index % len(columns)]
        if feature in numeric:
            series = pd.to_numeric(frame[feature], errors="coerce").dropna()
            default = float(defaults[feature])
            if feature in {"Month", "Hour"}:
                result[feature] = int(
                    column.number_input(
                        feature,
                        min_value=int(series.min()),
                        max_value=int(series.max()),
                        value=int(default),
                        step=1,
                        key=f"tree_input_{feature}",
                    )
                )
            else:
                step = max((float(series.max()) - float(series.min())) / 1000, 0.01)
                result[feature] = float(
                    column.number_input(
                        feature,
                        min_value=float(series.min()),
                        max_value=float(series.max()),
                        value=default,
                        step=step,
                        format="%.4f",
                        key=f"tree_input_{feature}",
                    )
                )
        else:
            options = sorted(frame[feature].dropna().astype(str).str.strip().unique())
            options = [value for value in options if value]
            if not options:
                column.warning(f"No observed categories for {feature}.")
                result[feature] = ""
            else:
                default = str(defaults[feature])
                selected_index = options.index(default) if default in options else 0
                result[feature] = column.selectbox(
                    feature,
                    options,
                    index=selected_index,
                    key=f"tree_input_{feature}",
                )
    return pd.DataFrame([result], columns=model.feature_names_in_)


def _prediction_path(model, input_frame: pd.DataFrame) -> list[str]:
    preprocessor = model.named_steps["preprocessor"]
    classifier = model.named_steps["classifier"]
    transformed = preprocessor.transform(input_frame)
    tree = classifier.tree_
    feature_names = preprocessor.get_feature_names_out()
    node_indicator = classifier.decision_path(transformed)
    leaf = int(classifier.apply(transformed)[0])
    visited = node_indicator.indices[
        node_indicator.indptr[0] : node_indicator.indptr[1]
    ]
    steps: list[str] = []
    for node in visited:
        if node == leaf or tree.feature[node] == _tree.TREE_UNDEFINED:
            continue
        feature_index = tree.feature[node]
        threshold = float(tree.threshold[node])
        value = float(transformed[0, feature_index])
        direction = "left" if value <= threshold else "right"
        steps.append(
            f"Node {node}: `{feature_names[feature_index]}` = {value:.4g} "
            f"{'≤' if direction == 'left' else '>'} {threshold:.4g} → {direction} child"
        )
    steps.append(f"Leaf node {leaf}: predicted **{classifier.predict(transformed)[0]}**.")
    return steps


def render() -> None:
    page_header(
        "Decision Tree Explorer",
        "Inspect and query the existing trained magnitude-band classifier. "
        "No replacement tree or synthetic example is trained here.",
        eyebrow="Interactive Model Inspection",
    )
    frame = load_page_data()
    report = load_page_report("decision_tree/decision_tree_metrics.json")
    if frame is None or report is None:
        return

    try:
        model, version_warnings = load_saved_model()
    except (OSError, ImportError, ValueError, AttributeError) as error:
        LOGGER.warning("Could not load saved decision-tree model (%s).", type(error).__name__)
        st.error(
            "The saved model could not be loaded in this Python environment. "
            "Install the dashboard requirements, including the recorded "
            "scikit-learn version, then restart Streamlit."
        )
        st.caption(f"Model loading error type: {type(error).__name__}")
        return

    for warning in version_warnings:
        st.warning(f"Model compatibility notice: {warning}")
    if METADATA_PATH.is_file():
        try:
            metadata = json.loads(METADATA_PATH.read_text(encoding="utf-8-sig"))
            st.caption(
                f"Saved artifact target: {metadata.get('target')} · "
                f"criterion: {metadata.get('best_params', {}).get('criterion')} · "
                f"recorded scikit-learn: {metadata.get('scikit_learn_version')}"
            )
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
            st.warning(f"Model metadata could not be read: {error}")

    classifier = model.named_steps["classifier"]
    tree = classifier.tree_
    root_counts = tree.value[0][0].tolist()
    root_entropy = _entropy(root_counts)
    root_children = (int(tree.children_left[0]), int(tree.children_right[0]))
    if root_children[0] != _tree.TREE_LEAF and root_children[1] != _tree.TREE_LEAF:
        left_node, right_node = root_children
        total = tree.weighted_n_node_samples[0]
        weighted_children = (
            tree.weighted_n_node_samples[left_node] * tree.impurity[left_node]
            + tree.weighted_n_node_samples[right_node] * tree.impurity[right_node]
        ) / total
        root_gain = float(tree.impurity[0] - weighted_children)
    else:
        root_gain = 0.0

    metric_row(
        [
            ("Tree Nodes", f"{tree.node_count:,}", "Total decision and leaf nodes in the saved tree."),
            ("Tree Depth", f"{tree.max_depth}", "Maximum path depth from root to leaf."),
            ("Leaf Nodes", f"{tree.n_leaves:,}", "Terminal prediction leaves."),
            ("Root Entropy", f"{root_entropy:.4f} bits", "Shannon entropy of the training distribution at node 0."),
        ]
    )

    st.write("")
    summary, formulas = st.columns([1.2, 1], gap="large")
    with summary:
        with st.container(border=True):
            st.markdown('<p class="ea-card-title">Model & Target</p>', unsafe_allow_html=True)
            st.write(
                "The saved scikit-learn pipeline classifies the `MagnitudeBand` of "
                "a recorded catalog event using depth, coordinates, UTC month/hour, "
                "event type, network, project region, and day/night band."
            )
            st.write(
                f"Root node: **node 0** · splitting feature: "
                f"`{model.named_steps['preprocessor'].get_feature_names_out()[tree.feature[0]]}` "
                f"· threshold: `{tree.threshold[0]:.4g}`."
            )
            st.write(
                f"Root weighted information gain from the trained split: "
                f"**{root_gain:.4f} bits**. This value is computed from the "
                "saved tree's node sample weights and entropy impurities."
            )
            st.write(
                "**Internal nodes** apply binary threshold rules; **leaf nodes** "
                "contain the class distribution and predicted class. Splitting "
                "stops according to the fitted tree's learned structure and "
                "`min_samples_leaf=5`."
            )

    with formulas:
        with st.container(border=True):
            st.markdown('<p class="ea-card-title">Splitting Criteria</p>', unsafe_allow_html=True)
            st.latex(r"H(S)=-\sum_i p(i)\log_2 p(i)")
            st.latex(r"IG=H(\text{parent})-\sum_j \frac{|S_j|}{|S|}H(S_j)")
            st.write(
                "The selected model uses entropy. Grid search tested Gini and "
                "entropy; Gini impurity is "
                r"$G(S)=1-\sum_i p(i)^2$"
                " and was not selected for this saved artifact."
            )
            st.info(
                "This is scikit-learn's binary CART-style tree with entropy "
                "splitting. The criterion name does not make it ID3 or C4.5; "
                "no separate ID3/C4.5 implementation was found."
            )

    st.write("")
    section_heading("Trained Tree Visualization")
    with st.container(border=True):
        if TREE_IMAGE_PATH.is_file():
            st.image(
                str(TREE_IMAGE_PATH),
                caption="Existing visualization generated from the saved trained pipeline.",
                width="stretch",
            )
        else:
            st.warning("The saved project tree visualization is missing.")

    st.write("")
    section_heading(
        "Interactive Prediction (Saved Model)",
        "Adjust observed catalog inputs within the cleaned dataset's numeric ranges and categories.",
    )
    with st.container(border=True):
        input_frame = _interactive_input(frame, model)
        prediction = model.predict(input_frame)[0]
        probabilities = model.predict_proba(input_frame)[0]
        st.success(f"Saved tree prediction: **{prediction}**")
        probability_frame = pd.DataFrame(
            {"Magnitude band": classifier.classes_, "Probability": probabilities}
        ).sort_values("Probability", ascending=False)
        left, right = st.columns([1, 1.2], gap="large")
        left.dataframe(
            probability_frame.style.format({"Probability": "{:.3f}"}),
            hide_index=True,
            width="stretch",
        )
        with right:
            st.markdown("**Decision path through the fitted tree**")
            for step in _prediction_path(model, input_frame):
                st.write(step)

    st.write("")
    section_heading("Recorded Holdout Results")
    evaluation = report["evaluation"]
    st.dataframe(
        pd.DataFrame(
            [
                {"Metric": "Accuracy", "Value": evaluation["accuracy"]},
                {"Metric": "Macro precision", "Value": evaluation["macro_precision"]},
                {"Metric": "Macro recall", "Value": evaluation["macro_recall"]},
                {"Metric": "Macro F1", "Value": evaluation["macro_f1"]},
                {"Metric": "Weighted F1", "Value": evaluation["weighted_f1"]},
            ]
        ).style.format({"Value": "{:.4f}"}),
        hide_index=True,
        width="stretch",
    )
    st.caption(
        "The Great (≥8.0) class has one record, assigned to training; "
        "its holdout performance is not measurable. This classification "
        "describes already recorded events and is not an earthquake forecast."
    )
