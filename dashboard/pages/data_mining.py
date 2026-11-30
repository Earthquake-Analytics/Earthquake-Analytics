from __future__ import annotations

import pandas as pd
import streamlit as st

from dashboard.components.chrome import metric_row, page_header, section_heading
from dashboard.utils.data import load_page_report


def render() -> None:
    page_header(
        "Data Mining",
        "Algorithms and metrics are read directly from the project source and generated reports; "
        "no algorithm or score is inferred from documentation alone.",
        eyebrow="Pattern Mining & Classification",
    )

    association = load_page_report("association_mining/association_metrics.json")
    tree = load_page_report("decision_tree/decision_tree_metrics.json")
    if association is None or tree is None:
        return

    metric_row(
        [
            (
                "Apriori Transactions",
                f"{association['transactions']:,}",
                "Cleaned catalog events encoded as 7 categorical items each.",
            ),
            (
                "Rules Found / Exported",
                f"{association['rules_found_at_selected_thresholds']:,} / {association['rules_exported']:,}",
                f"Selected thresholds: support ≥ {association['selected_min_support']:.2f}, confidence ≥ {association['selected_min_confidence']:.2f}.",
            ),
            (
                "Tree Holdout Accuracy",
                f"{tree['evaluation']['accuracy']:.3f}",
                "Stratified 80/20 split accuracy across recorded catalog rows.",
            ),
            (
                "Tree Macro F1",
                f"{tree['evaluation']['macro_f1']:.3f}",
                "Unweighted class-average F1 revealing rare-class imbalance.",
            ),
        ]
    )

    st.write("")
    section_heading(
        "Implemented Algorithms",
        "Summary of the executed Apriori and DecisionTreeClassifier runs.",
    )
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Algorithm": "Apriori association-rule mining",
                    "Task": "Frequent itemsets and categorical co-occurrence rules",
                    "Actual run": (
                        f"{association['transactions']:,} transactions; "
                        f"{association['rules_found_at_selected_thresholds']:,} rules found, "
                        f"{association['rules_exported']:,} exported"
                    ),
                    "Result artifact": "reports/association_mining/association_metrics.json",
                },
                {
                    "Algorithm": "scikit-learn DecisionTreeClassifier",
                    "Task": "MagnitudeBand classification for recorded events",
                    "Actual run": (
                        f"Accuracy {tree['evaluation']['accuracy']:.3f}; "
                        f"macro F1 {tree['evaluation']['macro_f1']:.3f}; "
                        f"{tree['rows']:,} catalog rows"
                    ),
                    "Result artifact": "reports/decision_tree/decision_tree_metrics.json",
                },
            ]
        ),
        hide_index=True,
        width="stretch",
    )

    st.write("")
    left, right = st.columns(2, gap="large")
    with left:
        with st.container(border=True):
            st.markdown("### Apriori Association Rules")
            st.write(
                "**Definition.** A frequent-itemset method that identifies "
                "categorical combinations meeting a minimum support threshold, "
                "then derives directional association rules."
            )
            st.write(
                "**Project purpose.** Summarize co-occurrences among each event's "
                "depth band, magnitude band, region, day/night band, quality band, "
                "event type, and network."
            )
            st.write(
                "**Working principle.** One catalog event becomes a transaction of "
                "seven `field=value` items. Apriori searches frequent itemsets "
                "(maximum length 3); rules are filtered and ranked by lift, "
                "confidence, and support."
            )
            st.write(
                "**Inputs / output.** 14,957 cleaned event transactions; 28 "
                "one-hot categorical items. The selected support is "
                f"{association['selected_min_support']:.2f} and confidence is "
                f"{association['selected_min_confidence']:.2f}. The run found "
                f"{association['rules_found_at_selected_thresholds']} rules and "
                f"exported {association['rules_exported']}."
            )
            top = association.get("top_rule", {})
            if top:
                st.info(
                    f"Recorded top rule: `{top['antecedents']}` → "
                    f"`{top['consequents']}` · support {top['support']:.4f}, "
                    f"confidence {top['confidence']:.3f}, lift {top['lift']:.3f}."
                )
            st.write(
                "**Advantages.** Interpretable rule metrics; supports threshold "
                "experiments; missing categories are represented explicitly."
            )
            st.write(
                "**Limitations.** Rules depend on the selected catalog and "
                "thresholds; rare patterns can be unstable. Association is not "
                "causation, risk estimation, or earthquake prediction."
            )

    with right:
        with st.container(border=True):
            st.markdown("### Decision-Tree Classifier")
            st.write(
                "**Definition.** A supervised tree classifier that recursively "
                "splits feature space to assign a class label."
            )
            st.write(
                "**Project purpose.** Classify the magnitude band of an event "
                "already present in the USGS catalog."
            )
            st.write(
                "**Working principle.** The pipeline imputes numeric/categorical "
                "values, one-hot encodes categories, and selects splits using the "
                "criterion tuned on the training data. The saved model uses "
                f"`{tree['tuning']['best_params']['criterion']}`."
            )
            st.write(
                "**Inputs / output.** Depth, latitude, longitude, UTC month/hour, "
                "event type, network, project region, and day/night band → "
                "`MagnitudeBand`."
            )
            st.write(
                f"**Actual results.** Holdout accuracy "
                f"{tree['evaluation']['accuracy']:.3f}; macro F1 "
                f"{tree['evaluation']['macro_f1']:.3f}; weighted F1 "
                f"{tree['evaluation']['weighted_f1']:.3f}. The Great class has "
                "one training record and no holdout support."
            )
            st.write(
                "**Advantages.** The saved model is inspectable and can express "
                "non-linear threshold rules; it supports an interactive "
                "feature-to-prediction demonstration."
            )
            st.write(
                "**Limitations.** Severe class imbalance and low macro F1; "
                "location/time inputs describe recorded events, not validated "
                "pre-event predictors. The output is not a forecast or warning."
            )

    st.write("")
    section_heading("Algorithm Comparison")
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Method": "Apriori",
                    "Learning style": "Unsupervised pattern mining",
                    "Output": "Frequent itemsets and association rules",
                    "Evaluation/result": (
                        f"Support {association['selected_min_support']}; "
                        f"confidence {association['selected_min_confidence']}; "
                        f"{association['rules_exported']} rules exported"
                    ),
                    "Interpretation": "Descriptive co-occurrence; not causal",
                },
                {
                    "Method": "DecisionTreeClassifier",
                    "Learning style": "Supervised classification",
                    "Output": "MagnitudeBand class",
                    "Evaluation/result": (
                        f"Accuracy {tree['evaluation']['accuracy']:.3f}; "
                        f"macro F1 {tree['evaluation']['macro_f1']:.3f}"
                    ),
                    "Interpretation": "Classifies already recorded events",
                },
            ]
        ),
        hide_index=True,
        width="stretch",
    )

    with st.expander("Algorithm names explicitly not established by this source"):
        st.write(
            "The trained classifier is scikit-learn `DecisionTreeClassifier`, "
            "a binary CART-style tree configured with entropy. Grid search "
            "tested Gini and entropy, with entropy selected for the saved "
            "model. An entropy criterion does not make it ID3 or C4.5; no "
            "separate ID3 or C4.5 implementation was found."
        )
