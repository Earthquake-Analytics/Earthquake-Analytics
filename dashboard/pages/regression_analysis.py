from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.chrome import (
    metric_row,
    page_header,
    render_svg,
    section_heading,
    style_plotly_figure,
)
from dashboard.utils.data import PROJECT_ROOT, load_page_report


MODEL_NOTES = {
    "Training-mean baseline": {
        "definition": "A reference predictor that always returns the mean target value from the training period.",
        "equation": "ŷ = mean(y_train)",
        "features": "None; target mean only.",
        "selection": "Benchmark for judging whether fitted models improve on a simple reference.",
    },
    "Simple linear regression": {
        "definition": "Models a linear relationship between depth and recorded magnitude.",
        "equation": "mag_hat = β₀ + β₁ × depth",
        "features": "Independent: depth · Dependent: catalog magnitude (mag).",
        "selection": "Provides an interpretable one-feature baseline for the regression experiment.",
    },
    "Multiple linear regression": {
        "definition": "Models magnitude as a linear combination of numeric and one-hot categorical inputs.",
        "equation": "mag_hat = β₀ + Σ βⱼxⱼ",
        "features": "depth, latitude, longitude, nst, gap, rms, RegionGroup, type, net → mag.",
        "selection": "Evaluates whether multiple catalog descriptors explain holdout variation.",
    },
    "Ridge regression": {
        "definition": "Linear regression with an L2 penalty on coefficients.",
        "equation": "argminβ (||y − Xβ||²₂ + α||β||²₂), α = 10",
        "features": "Same multiple inputs as multiple linear regression → mag.",
        "selection": "Adds coefficient regularization to reduce sensitivity to correlated or numerous encoded inputs.",
    },
    "Random Forest": {
        "definition": "An ensemble regressor that averages predictions from many decision trees.",
        "equation": "ŷ = (1 / T) Σₜ treeₜ(x), T = 300",
        "features": "Same multiple inputs as multiple linear regression → mag.",
        "selection": "Tests non-linear splits and interactions against linear models.",
    },
}


def render() -> None:
    page_header(
        "Regression Analysis",
        "Reported metrics and diagnostics are read from the existing 2025 holdout "
        "experiment; this page does not retrain models or synthesize scores.",
        eyebrow="Retrospective Magnitude Estimation",
    )
    report = load_page_report("regression_analysis.json")
    if report is None:
        return

    models = report.get("models", [])
    if not models:
        st.warning("The existing regression report contains no model results.")
        return
    results = pd.DataFrame(
        [
            {
                "Model": item["name"],
                "MAE": item["mae"],
                "MSE": item["mse"],
                "RMSE": item["rmse"],
                "R²": item["r2"],
            }
            for item in models
        ]
    )
    selected = min(models, key=lambda item: item["rmse"])
    baseline = next(
        (item for item in models if item["name"] == "Training-mean baseline"),
        None,
    )
    improvement = (
        (baseline["rmse"] - selected["rmse"]) / baseline["rmse"] * 100
        if baseline and baseline["rmse"]
        else None
    )

    st.caption(
        f"Target: {report['target']} · Train: UTC {report['train_year_utc']} "
        f"({report['train_rows']:,} events) · Holdout: UTC "
        f"{report['test_year_utc']} ({report['test_rows']:,} events)"
    )
    metric_row(
        [
            ("Lowest Holdout RMSE", selected["name"], f"{selected['rmse']:.4f} magnitude units"),
            ("Holdout Rows", f"{report['test_rows']:,}", "No rows dropped in the reported experiment."),
            ("Selected Model R²", f"{selected['r2']:.3f}", "R² is measured on the 2025 holdout."),
            (
                "RMSE vs Baseline",
                f"-{improvement:.1f}%" if improvement is not None else "Not reported",
                "Reduction computed from the recorded baseline and selected RMSE.",
            ),
        ]
    )

    st.write("")
    section_heading(
        "Reported Model Comparison",
        "MAE and RMSE are in magnitude units; MSE is in squared-magnitude units. Lower errors and higher R² are preferred.",
    )
    st.dataframe(
        results.style.format(
            {"MAE": "{:.4f}", "MSE": "{:.4f}", "RMSE": "{:.4f}", "R²": "{:.4f}"}
        ),
        hide_index=True,
        width="stretch",
    )

    st.write("")
    chart_left, chart_right = st.columns(2, gap="large")
    with chart_left:
        with st.container(border=True):
            errors = results.melt(
                id_vars="Model",
                value_vars=["MAE", "RMSE"],
                var_name="Metric",
                value_name="Error",
            )
            err_fig = style_plotly_figure(
                px.bar(
                    errors,
                    x="Model",
                    y="Error",
                    color="Metric",
                    barmode="group",
                    title="Reported holdout error (lower is better)",
                ),
                height=390,
            )
            st.plotly_chart(err_fig, width="stretch")

    with chart_right:
        with st.container(border=True):
            r2_fig = style_plotly_figure(
                px.bar(
                    results,
                    x="Model",
                    y="R²",
                    color="R²",
                    color_continuous_scale=["#cbd5e1", "#2563eb", "#0f213a"],
                    title="Reported holdout R²",
                ),
                height=390,
            )
            st.plotly_chart(r2_fig, width="stretch")

    st.write("")
    section_heading("Existing Holdout Diagnostics")
    actual, residual = st.columns(2, gap="large")
    with actual:
        with st.container(border=True):
            st.markdown('<p class="ea-card-title">Actual vs Predicted</p>', unsafe_allow_html=True)
            render_svg(
                str(PROJECT_ROOT / "reports" / "figures" / "regression_actual_vs_predicted.svg"),
                caption="Existing report figure for the model selected by lowest holdout RMSE.",
            )
    with residual:
        with st.container(border=True):
            st.markdown('<p class="ea-card-title">Residual Diagnostics</p>', unsafe_allow_html=True)
            render_svg(
                str(PROJECT_ROOT / "reports" / "figures" / "regression_residual_diagnostics.svg"),
                caption="Existing report residual analysis uses the multiple linear regression model.",
            )

    st.write("")
    section_heading("Algorithms, Equations, and Features")
    for model in models:
        name = model["name"]
        note = MODEL_NOTES.get(name)
        if note is None:
            st.warning(f"No verified explanation is available for report model {name!r}.")
            continue
        with st.expander(f"{name} · holdout RMSE {model['rmse']:.4f}"):
            st.write(note["definition"])
            st.code(note["equation"], language="text")
            st.write(f"**Variables.** {note['features']}")
            st.write(f"**Why selected.** {note['selection']}")
            st.write(
                f"**Recorded results.** MAE {model['mae']:.4f}; "
                f"MSE {model['mse']:.4f}; RMSE {model['rmse']:.4f}; "
                f"R² {model['r2']:.4f}."
            )
            st.caption(
                "These are retrospective estimates of reported magnitude for "
                "events already in a catalog filtered to magnitude ≥4.5; "
                "they are not earthquake occurrence forecasts or warnings."
            )

    st.write("")
    with st.container(border=True):
        st.markdown('<p class="ea-card-title">Experiment Scope & Limitations</p>', unsafe_allow_html=True)
        st.write(
            "The training period is UTC 2024 and the held-out period is UTC 2025. "
            "The multi-feature inputs are depth, latitude, longitude, `nst`, `gap`, "
            "`rms`, `RegionGroup`, event `type`, and network `net`. Magnitude-derived "
            "fields and `magType` were excluded. The report notes that several "
            "catalog-quality descriptors are post-detection measurements, the "
            "dataset is limited to two years and magnitude ≥4.5, and model "
            "associations are not causal."
        )

    with st.expander("Reported regression diagnostics"):
        diagnostics = report.get("diagnostics")
        if diagnostics:
            st.json(diagnostics)
        else:
            st.info(
                "The detailed diagnostics are preserved in "
                "reports/regression_analysis.md; no additional metrics are generated here."
            )
