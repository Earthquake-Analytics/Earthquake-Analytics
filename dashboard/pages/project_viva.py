from __future__ import annotations

import streamlit as st

from dashboard.components.chrome import page_header, section_heading
from dashboard.utils.data import load_page_report


TOPICS = [
    (
        "1. Problem statement",
        "USGS catalog records need validation and a consistent analytical model "
        "before they can be compared by time, region, magnitude, and depth. "
        "The project demonstrates a reproducible batch analytics workflow.",
    ),
    (
        "2. Objectives",
        "Collect and curate a bounded catalog snapshot; build a PostgreSQL "
        "dimensional warehouse; run OLAP summaries; explore classification, "
        "regression, and association rules; document future distributed and "
        "streaming options.",
    ),
    (
        "3. Dataset collection",
        "The source is the USGS FDSN Event Web Service. The existing query "
        "covers the global UTC period 2024-01-01–2025-12-31 with minimum "
        "magnitude 4.5, and records the extraction parameters and row count.",
    ),
    (
        "4. Data preprocessing",
        "The Python cleaning stage validates source fields, preserves optional "
        "missing values, derives time/magnitude/depth/region categories, and "
        "writes a separate cleaned CSV. The reported snapshot retained all "
        "14,957 rows and did not impute missing optional fields.",
    ),
    (
        "5. Data warehouse architecture",
        "The implemented path is batch extraction and curation into PostgreSQL "
        "staging, dimensions, and two facts. Distributed and streaming diagrams "
        "are proposals, not deployed systems.",
    ),
    (
        "6. ETL",
        "Extract retrieves and validates the USGS CSV; transform applies "
        "documented cleaning and derived categories; load validates staging "
        "values and upserts current event state with lineage, revisions, and "
        "a daily regional aggregate.",
    ),
    (
        "7. OLAP",
        "Read-only SQL supports annual/monthly trends, magnitude/depth "
        "distributions, regional comparisons, event-type slices, and date "
        "drill-down/roll-up. Event and daily facts must not be joined to count "
        "events because their grains differ.",
    ),
    (
        "8. Distributed computing",
        "The proposed design uses partitioned batch input and Spark parallel "
        "ETL, with distributed storage/serving options. No Spark cluster, "
        "Citus deployment, or distributed benchmark is implemented.",
    ),
    (
        "9. Streaming architecture",
        "The proposed design uses a Kafka producer/broker, Spark Structured "
        "Streaming, ClickHouse, and Grafana, with replay and batch "
        "reconciliation. No real-time service or latency result is implemented.",
    ),
    (
        "10. Data mining",
        "The implemented mining algorithms are Apriori association-rule "
        "mining and scikit-learn DecisionTreeClassifier. The tree is a binary "
        "CART-style tree configured with entropy; the project does not implement "
        "ID3 or C4.5 separately.",
    ),
    (
        "11. Regression",
        "The reported comparison includes a mean baseline and four regressors: "
        "simple and multiple LinearRegression, Ridge, and RandomForestRegressor. "
        "Training uses 2024 and the holdout uses 2025.",
    ),
    (
        "12. Decision tree",
        "The saved pipeline predicts the magnitude band of a recorded event "
        "from depth, coordinates, UTC month/hour, type, network, region, and "
        "day/night band. It is not a future earthquake predictor.",
    ),
    (
        "13. Results",
        "The documented warehouse snapshot has 14,957 event rows and 1,709 "
        "regional daily rows with zero recorded aggregate mismatches. The "
        "reported Random Forest regression holdout R² is about 0.477; tree "
        "holdout accuracy is about 0.666 with macro F1 about 0.219. These "
        "results apply only to the selected catalog and split.",
    ),
    (
        "14. Limitations",
        "The catalog is restricted to magnitude ≥4.5 and two years; USGS may "
        "revise records; event regions/bands are project-defined; the tree has "
        "extreme class imbalance; quality descriptors can be post-detection; "
        "and distributed/streaming components are untested proposals.",
    ),
    (
        "15. Future scope",
        "Benchmark larger inputs and end-to-end batch runtimes before scaling "
        "out; build and validate the separate Power BI report; evaluate "
        "streaming only for a defined freshness requirement; add reproducible "
        "runtime monitoring and tests without presenting results as warnings.",
    ),
]

FAQS = [
    (
        "What is the grain of the event fact?",
        "One current warehouse row per USGS event ID.",
    ),
    (
        "What is the grain of the daily seismicity fact?",
        "One sparse row per observed project region × UTC date.",
    ),
    (
        "Why should the two fact tables not be joined for event totals?",
        "They store different grains; joining can multiply event rows. Use the "
        "event fact for event-level counts and the daily fact for daily aggregates.",
    ),
    (
        "Which regression model had the lowest reported holdout RMSE?",
        "Random Forest, RMSE 0.2671 on the 2025 holdout, compared with 0.3696 "
        "for the training-mean baseline.",
    ),
    (
        "Why can accuracy be misleading for the decision tree?",
        "Magnitude classes are highly imbalanced: 11,320 Light events versus "
        "one Great event. Macro F1 (0.2193) reveals weak rare-class performance "
        "that aggregate accuracy alone hides.",
    ),
    (
        "Does the tree use ID3 or C4.5?",
        "The saved model is scikit-learn DecisionTreeClassifier, a binary "
        "CART-style tree using entropy. No separate ID3 or C4.5 implementation "
        "was found.",
    ),
    (
        "Are the model results earthquake predictions?",
        "No. They classify or estimate catalog attributes for recorded events; "
        "they are not occurrence forecasts, warnings, or hazard estimates.",
    ),
    (
        "What is the difference between batch and streaming in this project?",
        "Batch is the implemented historical extract/load/report process. "
        "Streaming is a proposed future design and has not been built or measured.",
    ),
    (
        "What does Apriori lift mean?",
        "Lift compares a rule's confidence with the consequent's overall "
        "prevalence. Lift above 1 indicates an association in this sample, "
        "not causality or a 50% risk increase.",
    ),
    (
        "Is Power BI complete?",
        "Power BI tables, relationships, DAX, and page layouts are documented "
        "and CSV exports exist; the guide says a .pbix and connector refresh "
        "have not been tested.",
    ),
]


def render() -> None:
    page_header(
        "Project Explanation & Viva",
        "A presentation-ready walkthrough grounded in the existing source, "
        "warehouse reports, and recorded model results.",
        eyebrow="Technical Defense & Q&A",
    )

    tab_walkthrough, tab_faq = st.tabs(
        ["15-Topic Walkthrough", "Viva Questions & Quick Reference"]
    )

    with tab_walkthrough:
        col_left, col_right = st.columns(2, gap="large")
        midpoint = (len(TOPICS) + 1) // 2
        for column, subset in [(col_left, TOPICS[:midpoint]), (col_right, TOPICS[midpoint:])]:
            with column:
                for title, explanation in subset:
                    with st.container(border=True):
                        st.markdown(f'<p class="ea-card-title">{title}</p>', unsafe_allow_html=True)
                        st.write(explanation)

    with tab_faq:
        section_heading("Frequently Asked Viva Questions")
        for question, answer in FAQS:
            with st.expander(question):
                st.write(answer)

        regression = load_page_report("regression_analysis.json")
        tree = load_page_report("decision_tree/decision_tree_metrics.json")
        if regression and tree:
            st.write("")
            section_heading("Quick Results Reference")
            best_regression = min(regression["models"], key=lambda item: item["rmse"])
            evaluation = tree["evaluation"]
            st.dataframe(
                [
                    {
                        "Analysis": "Regression",
                        "Recorded result": (
                            f"{best_regression['name']}: RMSE {best_regression['rmse']:.4f}, "
                            f"R² {best_regression['r2']:.4f} (2025 holdout)"
                        ),
                    },
                    {
                        "Analysis": "Decision tree",
                        "Recorded result": (
                            f"Accuracy {evaluation['accuracy']:.4f}, "
                            f"macro F1 {evaluation['macro_f1']:.4f} "
                            "(stratified holdout)"
                        ),
                    },
                ],
                hide_index=True,
                width="stretch",
            )

    st.write("")
    st.warning(
        "Avoid claiming that these retrospective catalog analyses predict "
        "future earthquakes. State clearly that the distributed and streaming "
        "architectures are proposed, not implemented."
    )
