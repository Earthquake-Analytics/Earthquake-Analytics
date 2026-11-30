"""Mine interpretable association rules from categorical catalog attributes.

The cleaned source CSV is read-only. Each event becomes one transaction with
one item for each selected categorical field; no IDs, numeric measurements,
or derived Boolean flags are used.
"""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import mlxtend
import numpy as np
import pandas as pd
import seaborn as sns
from mlxtend.frequent_patterns import apriori, association_rules
from mlxtend.preprocessing import TransactionEncoder


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_PATH = PROJECT_ROOT / "data" / "processed" / "usgs_earthquakes_cleaned.csv"
OUTPUT_DIR = PROJECT_ROOT / "reports" / "association_mining"
RULES_PATH = OUTPUT_DIR / "association_rules.csv"
SUMMARY_PATH = OUTPUT_DIR / "association_summary.md"
METRICS_PATH = OUTPUT_DIR / "association_metrics.json"

REQUIRED_FIELDS = [
    "DepthBand",
    "MagnitudeBand",
    "RegionGroup",
    "DayNightBand",
    "QualityBand",
    "type",
    "net",
]
SUPPORT_THRESHOLDS = (0.05, 0.02, 0.01)
CONFIDENCE_THRESHOLDS = (0.60, 0.75, 0.90)
MAX_ITEMSET_LENGTH = 3
MAX_EXPORTED_RULES = 100
RANDOM_STATE = 42
RULE_COLUMNS = [
    "antecedents",
    "consequents",
    "antecedent_support",
    "consequent_support",
    "support",
    "confidence",
    "lift",
    "leverage",
    "conviction",
    "zhangs_metric",
    "min_support_threshold",
    "min_confidence_threshold",
]


class MiningError(Exception):
    """Raised when the source data cannot be mined without ambiguity."""


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def load_transactions(path: Path) -> tuple[list[list[str]], dict[str, int], str]:
    if not path.is_file():
        raise MiningError(f"Cleaned dataset not found: {path}")

    transactions: list[list[str]] = []
    missing_counts = {field: 0 for field in REQUIRED_FIELDS}
    try:
        with path.open("r", encoding="utf-8-sig", newline="") as source:
            reader = csv.DictReader(source, strict=True)
            columns = reader.fieldnames or []
            if not columns or len(columns) != len(set(columns)):
                raise MiningError("CSV has a missing or duplicate header.")
            missing_columns = set(REQUIRED_FIELDS).difference(columns)
            if missing_columns:
                raise MiningError(
                    "CSV is missing required categorical columns: "
                    + ", ".join(sorted(missing_columns))
                )

            for row_number, row in enumerate(reader, start=2):
                if None in row or any(value is None for value in row.values()):
                    raise MiningError(
                        f"CSV row {row_number} does not match the header width."
                    )

                transaction = []
                for field in REQUIRED_FIELDS:
                    value = row[field].strip()
                    if not value:
                        value = "<MISSING>"
                        missing_counts[field] += 1
                    transaction.append(f"{field}={value}")
                transactions.append(transaction)
    except (OSError, UnicodeDecodeError, csv.Error) as error:
        raise MiningError(f"Could not parse cleaned CSV: {error}") from error

    if not transactions:
        raise MiningError("Cleaned CSV contains no event transactions.")
    return transactions, missing_counts, sha256_file(path)


def prettify_itemset(items: Any) -> str:
    return " AND ".join(sorted(str(item) for item in items))


def mine_threshold_grid(
    one_hot: pd.DataFrame,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], pd.DataFrame]:
    experiments: list[dict[str, Any]] = []
    candidates: list[dict[str, Any]] = []
    itemsets_by_support: dict[float, pd.DataFrame] = {}

    for min_support in SUPPORT_THRESHOLDS:
        frequent = apriori(
            one_hot,
            min_support=min_support,
            use_colnames=True,
            max_len=MAX_ITEMSET_LENGTH,
            low_memory=True,
        )
        itemsets_by_support[min_support] = frequent
        if frequent.empty or not frequent["itemsets"].map(len).gt(1).any():
            generated_rules = pd.DataFrame()
        else:
            generated_rules = association_rules(
                frequent,
                num_itemsets=len(one_hot),
                metric="confidence",
                min_threshold=min(CONFIDENCE_THRESHOLDS),
            )

        for min_confidence in CONFIDENCE_THRESHOLDS:
            filtered = (
                generated_rules.loc[
                    generated_rules["confidence"] >= min_confidence
                ].copy()
                if not generated_rules.empty
                else pd.DataFrame()
            )
            count = int(len(filtered))
            experiments.append(
                {
                    "min_support": min_support,
                    "min_confidence": min_confidence,
                    "frequent_itemsets": int(len(frequent)),
                    "frequent_itemsets_with_multiple_items": (
                        int(frequent["itemsets"].map(len).gt(1).sum())
                        if not frequent.empty
                        else 0
                    ),
                    "rules_found": count,
                }
            )
            if count:
                candidates.append(
                    {
                        "min_support": min_support,
                        "min_confidence": min_confidence,
                        "frequent": frequent,
                        "rules": filtered,
                    }
                )

    valid = [
        candidate
        for candidate in candidates
        if len(candidate["rules"]) <= MAX_EXPORTED_RULES
    ]
    if valid:
        # Prefer the widest support coverage, then use a stricter confidence
        # threshold if multiple settings produce a manageable rule set.
        selected = min(
            valid,
            key=lambda candidate: (
                candidate["min_support"],
                -candidate["min_confidence"],
            ),
        )
    elif candidates:
        # Keep a bounded report if even the strictest candidate is large.
        selected = min(
            candidates,
            key=lambda candidate: (
                -candidate["min_confidence"],
                candidate["min_support"],
            ),
        )
    else:
        selected = {
            "min_support": SUPPORT_THRESHOLDS[-1],
            "min_confidence": CONFIDENCE_THRESHOLDS[-1],
            "frequent": itemsets_by_support[SUPPORT_THRESHOLDS[-1]],
            "rules": pd.DataFrame(),
        }

    return experiments, candidates, selected


def export_rules(selected: dict[str, Any]) -> pd.DataFrame:
    raw_rules = selected["rules"]
    if raw_rules.empty:
        exported = pd.DataFrame(columns=RULE_COLUMNS)
    else:
        exported = raw_rules.rename(
            columns={
                "antecedent support": "antecedent_support",
                "consequent support": "consequent_support",
            }
        ).copy()
        exported["antecedents"] = exported["antecedents"].map(prettify_itemset)
        exported["consequents"] = exported["consequents"].map(prettify_itemset)
        exported["min_support_threshold"] = selected["min_support"]
        exported["min_confidence_threshold"] = selected["min_confidence"]
        exported = exported.sort_values(
            ["lift", "confidence", "support"],
            ascending=[False, False, False],
            kind="mergesort",
        ).head(MAX_EXPORTED_RULES)
        exported = exported[RULE_COLUMNS].reset_index(drop=True)
    exported.to_csv(RULES_PATH, index=False, encoding="utf-8")
    return exported


def save_charts(
    one_hot: pd.DataFrame,
    exported: pd.DataFrame,
    experiments: list[dict[str, Any]],
) -> list[str]:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    sns.set_theme(style="whitegrid", context="notebook")
    chart_paths = []

    item_support = one_hot.mean().sort_values(ascending=False).head(20)
    figure, axis = plt.subplots(figsize=(11, 7), constrained_layout=True)
    sns.barplot(
        x=item_support.values,
        y=item_support.index,
        color="#3478a8",
        ax=axis,
    )
    axis.set(
        title="Most common categorical items",
        xlabel="Support (fraction of catalog events)",
        ylabel="Field=value",
    )
    path = OUTPUT_DIR / "top_item_support.png"
    figure.savefig(path, dpi=160)
    plt.close(figure)
    chart_paths.append(path.name)

    experiment_frame = pd.DataFrame(experiments)
    pivot = experiment_frame.pivot(
        index="min_confidence", columns="min_support", values="rules_found"
    )
    figure, axis = plt.subplots(figsize=(8, 5), constrained_layout=True)
    sns.heatmap(
        pivot,
        annot=True,
        fmt="g",
        cmap="Blues",
        cbar_kws={"label": "Rules meeting threshold"},
        ax=axis,
    )
    axis.set(
        title="Association-rule threshold experiment",
        xlabel="Minimum support",
        ylabel="Minimum confidence",
    )
    path = OUTPUT_DIR / "threshold_experiment.png"
    figure.savefig(path, dpi=160)
    plt.close(figure)
    chart_paths.append(path.name)

    figure, axis = plt.subplots(figsize=(10, 7), constrained_layout=True)
    if exported.empty:
        axis.text(
            0.5,
            0.5,
            "No rules met the selected thresholds.",
            ha="center",
            va="center",
            transform=axis.transAxes,
        )
        axis.set_axis_off()
    else:
        plot_data = exported.head(15).copy()
        plot_data["rule"] = plot_data.apply(
            lambda row: f"{row['antecedents']} → {row['consequents']}", axis=1
        )
        plot_data = plot_data.sort_values("lift", ascending=True)
        sns.barplot(
            data=plot_data,
            x="lift",
            y="rule",
            hue="confidence",
            palette="viridis",
            dodge=False,
            legend=False,
            ax=axis,
        )
        axis.set(
            title="Strongest exported rules by lift",
            xlabel="Lift (color shows confidence)",
            ylabel="Antecedent → consequent",
        )
    path = OUTPUT_DIR / "strongest_rules_by_lift.png"
    figure.savefig(path, dpi=160)
    plt.close(figure)
    chart_paths.append(path.name)
    return chart_paths


def make_summary(
    transactions: list[list[str]],
    one_hot_item_count: int,
    missing_counts: dict[str, int],
    input_hash: str,
    experiments: list[dict[str, Any]],
    selected: dict[str, Any],
    exported: pd.DataFrame,
    chart_paths: list[str],
) -> tuple[dict[str, Any], str]:
    raw_rule_count = int(len(selected["rules"]))
    frequent = selected["frequent"]
    experiment_lines = [
        "| Min support | Min confidence | Frequent itemsets | Rules found |",
        "|---:|---:|---:|---:|",
    ]
    for experiment in experiments:
        experiment_lines.append(
            f"| {experiment['min_support']:.2f} | "
            f"{experiment['min_confidence']:.2f} | "
            f"{experiment['frequent_itemsets']:,} | "
            f"{experiment['rules_found']:,} |"
        )

    if exported.empty:
        example_lines = [
            "No rules met the tested support and confidence thresholds. "
            "The itemset and threshold counts are still recorded; do not "
            "interpret this as proof that no associations exist."
        ]
    else:
        top = exported.iloc[0]
        support = float(top["support"])
        confidence = float(top["confidence"])
        lift = float(top["lift"])
        example_lines = [
            f"Example strongest exported rule: "
            f"`{top['antecedents']}` → `{top['consequents']}`.",
            f"- Support = {support:.4f} ({support * 100:.2f}%): this exact "
            "antecedent-and-consequent combination occurs in that share of "
            "all event transactions.",
            f"- Confidence = {confidence:.4f} ({confidence * 100:.2f}%): "
            "among transactions containing the antecedent, that share also "
            "contains the consequent.",
            f"- Lift = {lift:.4f}: the consequent occurs "
            f"{lift:.2f} times as often with this antecedent as its overall "
            "frequency would suggest (lift > 1 indicates positive association; "
            "lift = 1 indicates independence).",
        ]

    metrics: dict[str, Any] = {
        "analysis": "Apriori association rule mining over categorical USGS catalog records",
        "dataset_path": str(DATA_PATH.relative_to(PROJECT_ROOT)),
        "dataset_sha256": input_hash,
        "transactions": len(transactions),
        "categorical_fields": REQUIRED_FIELDS,
        "items_per_transaction": len(REQUIRED_FIELDS),
        "missing_or_blank_values_replaced_by_missing_item": missing_counts,
        "one_hot_item_count": one_hot_item_count,
        "frequent_itemsets_at_selected_support": int(len(frequent)),
        "frequent_itemsets_with_multiple_items_at_selected_support": (
            int(frequent["itemsets"].map(len).gt(1).sum())
            if not frequent.empty
            else 0
        ),
        "selected_min_support": selected["min_support"],
        "selected_min_confidence": selected["min_confidence"],
        "max_itemset_length": MAX_ITEMSET_LENGTH,
        "rules_found_at_selected_thresholds": raw_rule_count,
        "rules_exported": int(len(exported)),
        "max_exported_rules": MAX_EXPORTED_RULES,
        "threshold_experiments": experiments,
        "top_rule": (
            {
                "antecedents": str(exported.iloc[0]["antecedents"]),
                "consequents": str(exported.iloc[0]["consequents"]),
                "support": float(exported.iloc[0]["support"]),
                "confidence": float(exported.iloc[0]["confidence"]),
                "lift": float(exported.iloc[0]["lift"]),
            }
            if not exported.empty
            else None
        ),
        "charts": chart_paths,
        "settings": {
            "support_thresholds_tested": list(SUPPORT_THRESHOLDS),
            "confidence_thresholds_tested": list(CONFIDENCE_THRESHOLDS),
            "max_itemset_length": MAX_ITEMSET_LENGTH,
            "maximum_exported_rules": MAX_EXPORTED_RULES,
            "apriori_low_memory": True,
            "random_state": RANDOM_STATE,
        },
        "library_versions": {
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "mlxtend": mlxtend.__version__,
        },
        "generated_at_utc": datetime.now(timezone.utc)
        .isoformat(timespec="seconds")
        .replace("+00:00", "Z"),
        "interpretation_limitations": [
            "Association does not imply causation.",
            "These catalog-level rules cannot predict earthquakes.",
            "The catalog is restricted to magnitude >= 4.5 and 2024-2025.",
            "The bands and region groups are project-defined categories.",
            "Rare categories may have unstable estimates despite minimum support.",
        ],
    }

    summary = "\n".join(
        [
            "# Part H — Association rule mining",
            "",
            "## Method",
            "",
            "Each cleaned catalog row is one transaction containing exactly "
            "one `field=value` item for each selected field: "
            + ", ".join(f"`{field}`" for field in REQUIRED_FIELDS)
            + ". Missing or whitespace-only category values are represented "
            "explicitly as `<MISSING>` instead of dropping those events.",
            "",
            "The script one-hot encodes these transaction items and applies "
            "Apriori with itemsets capped at three items. It does not use "
            "event IDs, raw coordinates, continuous measurements, or "
            "magnitude/depth-derived Boolean flags. Rules are ranked by lift, "
            "then confidence and support; at most 100 are exported.",
            "",
            f"- Transactions: {len(transactions):,}.",
            f"- One-hot categorical items: {metrics['one_hot_item_count']:,}.",
            f"- Selected minimum support: {selected['min_support']:.2f}.",
            f"- Selected minimum confidence: {selected['min_confidence']:.2f}.",
            f"- Frequent itemsets at selected support: {len(frequent):,} "
            f"({metrics['frequent_itemsets_with_multiple_items_at_selected_support']:,} "
            "with more than one item).",
            f"- Rules at selected thresholds: {raw_rule_count:,}; "
            f"rules exported: {len(exported):,}.",
            "",
            "### Threshold experiment",
            "",
            *experiment_lines,
            "",
            "### Metric interpretation from an actual result",
            "",
            *example_lines,
            "",
            "Support measures prevalence of the whole rule in all transactions. "
            "Confidence is the conditional share of antecedent transactions "
            "that also contain the consequent. Lift compares that confidence "
            "with the consequent's overall prevalence. For example, lift 1.5 "
            "means the consequent appears 1.5 times as frequently as its "
            "unconditional rate among antecedent transactions; it does not "
            "mean a 50% earthquake risk.",
            "",
            "## Limitations",
            "",
            "- **Association does not imply causation.** These co-occurrences "
            "do not identify physical causes or mechanisms.",
            "- The rules describe the selected catalog only and **cannot "
            "predict earthquakes**, their timing, location, or magnitude.",
            "- Source selection is limited to global catalog events from "
            "2024–2025 with magnitude at least 4.5. Results may not transfer "
            "to smaller events or other periods.",
            "- `RegionGroup`, `QualityBand`, and the other bands are "
            "project-defined summaries, not official USGS classifications.",
            "- Support filtering reduces the influence of very rare patterns, "
            "but rare categories and changes in catalog reporting can still "
            "make apparent associations unstable.",
            "",
            "## Outputs and reproducibility",
            "",
            "- Rules: `association_rules.csv`.",
            "- Metrics/settings: `association_metrics.json`.",
            *[f"- Chart: `{chart}`." for chart in chart_paths],
            "- Run from the project root: "
            "`.\\.venv\\Scripts\\python.exe src\\association_mining\\association_rules.py`.",
            f"- Input SHA-256: `{input_hash}`.",
            f"- Generated UTC: `{metrics['generated_at_utc']}`.",
            "",
        ]
    )
    return metrics, summary


def main() -> int:
    try:
        transactions, missing_counts, input_hash = load_transactions(DATA_PATH)
        encoder = TransactionEncoder()
        encoded = encoder.fit(transactions).transform(transactions)
        one_hot = pd.DataFrame(
            encoded,
            columns=encoder.columns_,
            dtype=bool,
        )

        experiments, _, selected = mine_threshold_grid(one_hot)
        OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
        exported = export_rules(selected)
        chart_paths = save_charts(one_hot, exported, experiments)
        metrics, summary = make_summary(
            transactions,
            int(one_hot.shape[1]),
            missing_counts,
            input_hash,
            experiments,
            selected,
            exported,
            chart_paths,
        )
        METRICS_PATH.write_text(
            json.dumps(metrics, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        SUMMARY_PATH.write_text(summary, encoding="utf-8", newline="\n")
        if sha256_file(DATA_PATH) != input_hash:
            raise MiningError("Source CSV changed during analysis; outputs invalid.")
    except (MiningError, OSError, ValueError, TypeError, KeyError) as error:
        print(f"ERROR: {error}", file=sys.stderr)
        return 1

    print("Association rule mining completed.")
    print(f"Dataset: {DATA_PATH}")
    print(f"Transactions: {len(transactions):,}")
    print(f"One-hot categorical items: {one_hot.shape[1]:,}")
    print(
        f"Selected thresholds: support >= {selected['min_support']:.2f}, "
        f"confidence >= {selected['min_confidence']:.2f}; "
        f"itemsets={len(selected['frequent']):,}; "
        f"rules={len(selected['rules']):,}; exported={len(exported):,}"
    )
    print(f"Rules: {RULES_PATH}")
    print(f"Summary: {SUMMARY_PATH}")
    print(f"Metrics: {METRICS_PATH}")
    for chart in chart_paths:
        print(f"Chart: {OUTPUT_DIR / chart}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
