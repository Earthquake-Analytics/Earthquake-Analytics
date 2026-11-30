from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from dashboard.components.chrome import page_header, render_svg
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
    values = [
        ("Lowest holdout RMSE", selected["name"], f"{selected['rmse']:.4f} magnitude units"),
        ("Holdout rows", f"{report['test_rows']:,}", "No rows dropped in the reported experiment."),
        ("Selected model R²", f"{selected['r2']:.3f}", "R² is measured on the 2025 holdout."),
        ("RMSE improvement vs baseline", f"{improvement:.1f}%" if improvement is not None else "Not reported", "Computed from the report's recorded baseline and selected RMSE."),
    ]
    columns = st.columns(4)
    for column, (label, value, help_text) in zip(columns, values):
        column.metric(label, value, help=help_text)

    st.subheader("Reported model comparison")
    st.dataframe(
        results.style.format(
            {"MAE": "{:.4f}", "MSE": "{:.4f}", "RMSE": "{:.4f}", "R²": "{:.4f}"}
        ),
        hide_index=True,
        use_container_width=True,
    )
    st.caption("MAE, RMSE are in magnitude units; MSE is in squared-magnitude units. Lower errors and higher R² are preferred.")

    chart_left, chart_right = st.columns(2)
    with chart_left:
        errors = results.melt(
            id_vars="Model", value_vars=["MAE", "RMSE"], var_name="Metric", value_name="Error"
        )
        st.plotly_chart(
            px.bar(
                errors,
                x="Model",
                y="Error",
                color="Metric",
                barmode="group",
                title="Reported holdout error (lower is better)",
            ),
            use_container_width=True,
        )
    with chart_right:
        st.plotly_chart(
            px.bar(
                results,
                x="Model",
                y="R²",
                color="R²",
                color_continuous_scale="Teal",
                title="Reported holdout R²",
            ),
            use_container_width=True,
        )

    st.subheader("Existing holdout diagnostics")
    actual, residual = st.columns(2)
    with actual:
        st.markdown("**Actual versus predicted**")
        render_svg(
            str(PROJECT_ROOT / "reports" / "figures" / "regression_actual_vs_predicted.svg"),
            height=440,
        )
        st.caption("Existing report figure for the model selected by lowest holdout RMSE.")
    with residual:
        st.markdown("**Residual diagnostics**")
        render_svg(
            str(PROJECT_ROOT / "reports" / "figures" / "regression_residual_diagnostics.svg"),
            height=440,
        )
        st.caption("Existing report residual analysis uses the multiple linear regression model.")

    st.subheader("Algorithms, equations, and features")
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

    st.subheader("Experiment scope and limitations")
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
