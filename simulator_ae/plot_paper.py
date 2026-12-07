from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent


VIRT_EXP_LABELS = {
    "nostrategy5": "REVIMAP (Ablation)",
    "13": "REVIMAP",
    "135": "REVIMAP (Ideal)",
    "stategy3": "REVIMAP",
    "strategy3": "REVIMAP",
    None: "REVIMAP (Ablation)",
}


TRACE_FAMILY_ORDER = {
    "stressng512": 0,
    "stressng2048": 1,
    "stressng8192": 2,
    "bfs": 10,
    "bfs_newds": 11,
    "bfs_small": 12,
    "cc": 20,
    "cc_newds": 21,
    "cc_small": 22,
    "pagerank_newds": 30,
    "rebatch": 40,
    "xsbench": 50,
    "xsbench_small": 51,
}


DEFAULT_VIRT_ORDER = [
    "REVIMAP",
    "REVIMAP (Ablation)",
    "REVIMAP (Ideal)",
]


def normalize_exp(exp: object) -> str | None:
    if pd.isna(exp):
        return None
    exp_str = str(exp).strip()
    if exp_str.endswith(".0") and exp_str[:-2].isdigit():
        exp_str = exp_str[:-2]
    return exp_str


def safe_gmean(series: pd.Series) -> float:
    valid = pd.to_numeric(series, errors="coerce").dropna()
    valid = valid[valid > 0]
    if valid.empty:
        return float("nan")
    return float(np.exp(np.log(valid).mean()))


def instruction_label(count: int) -> str:
    if count >= 1_000_000_000:
        return f"{count // 1_000_000_000}B"
    if count >= 1_000_000:
        return f"{count // 1_000_000}M"
    if count >= 1_000:
        return f"{count // 1_000}K"
    return str(count)


def rename_trace_for_display(trace: str) -> str:
    rename_map = {
        "stressng512": "stressng-512M",
        "stressng2048": "stressng-2G",
        "stressng8192": "stressng-8G",
        "bfs_newds": "BFS",
        "bfs_small": "BFS (Small)",
        "cc_newds": "CC",
        "cc_small": "CC (Small)",
        "pagerank_newds": "PageRank",
        "rebatch": "Rebatch",
        "xsbench": "XSBench",
        "sqlite": "SQLite",
    }
    return rename_map.get(trace, trace)


def trace_sort_key(trace: str) -> tuple[int, str]:
    return (TRACE_FAMILY_ORDER.get(trace, 1000), trace)


def get_ordered_traces(traces: list[str] | set[str]) -> list[str]:
    return sorted([t for t in traces if pd.notna(t)], key=trace_sort_key)


def map_virt_strategy(row: pd.Series) -> str | None:
    config = row["Config"]
    exp = normalize_exp(row["Exp"])
    if config == "base.virt":
        return "Baseline Virt"
    if config == "utopia.virt":
        return "Utopia"
    if config == "revimap.virt":
        return VIRT_EXP_LABELS.get(exp)
    return None


def smart_ylim(values: list[float]) -> tuple[float, float]:
    valid = [v for v in values if pd.notna(v)]
    if not valid:
        return 0.0, 1.0
    min_val = min(valid)
    max_val = max(valid)
    if min_val > 0:
        spread = max_val - min_val
        if spread < 0.5 * min_val:
            return max(0.0, min_val - 0.2 * spread), max_val + 0.2 * spread
    return 0.0, max_val * 1.1 if max_val > 0 else 1.0


EXCLUDED_TRACES = {"bfs", "cc", "gups"}


def generate_speedup_overhead(df: pd.DataFrame, outdir: Path, instruction_count: int = 10_000_000_000) -> None:
    label = instruction_label(instruction_count)
    print(f"=== Generating speedup_overhead_{label} ===")

    data = df[
        (df["Instruction Count"] == instruction_count)
        & (~df["Config"].str.contains("virt", case=False, na=False))
        & (~df["Trace"].isin(EXCLUDED_TRACES))
    ].copy()

    def _map(row):
        config = row["Config"]
        exp = normalize_exp(row["Exp"])
        if config == "base":
            return "Baseline"
        if config == "utopia":
            return "Utopia"
        if config == "ech":
            return "ECH"
        if config == "revimap" and exp == "123":
            return "REVIMAP-2MB"
        if config == "revimap" and exp == "267":
            return "REVIMAP-64KB"
        return None

    if data.empty:
        return
    data["Strategy"] = data.apply(_map, axis=1)
    data.dropna(subset=["Strategy"], inplace=True)
    if data.empty:
        print("  No data")
        return

    traces = get_ordered_traces(data["Trace"].unique())
    plot_labels = [rename_trace_for_display(t) for t in traces] + ["GeoMean"]

    baseline_df = data[data["Strategy"] == "Baseline"].set_index("Trace")[
        "mmu.total_translation_latency"
    ]
    speedup_rows = []
    for _, row in data.iterrows():
        trace = row["Trace"]
        latency = row["mmu.total_translation_latency"]
        base_latency = baseline_df.get(trace)
        if pd.notna(latency) and pd.notna(base_latency) and base_latency > 0 and latency > 0:
            speedup_rows.append(
                {"Trace": trace, "Strategy": row["Strategy"], "value": base_latency / latency}
            )
    speedup_df = pd.DataFrame([row for row in speedup_rows if row["Strategy"] != "Baseline"])

    overhead_rows = []
    for _, row in data.iterrows():
        latency = row["mmu.total_translation_latency"]
        translations = row["mmu.num_translations"]
        if pd.notna(latency) and pd.notna(translations) and translations > 0:
            ideal_latency = translations / (2.9 * 0.000001)
            overhead_rows.append(
                {"Trace": row["Trace"], "Strategy": row["Strategy"], "value": latency / ideal_latency}
            )
    overhead_df = pd.DataFrame(overhead_rows)

    if speedup_df.empty or overhead_df.empty:
        print("  No data after filtering")
        return

    speedup_order = ["Utopia", "ECH", "REVIMAP-2MB", "REVIMAP-64KB"]
    overhead_order = ["Utopia", "ECH", "REVIMAP-2MB", "REVIMAP-64KB"]

    colors = plt.cm.Set2(np.linspace(0, 1, len(speedup_order)))
    hatches = ["//", "\\\\", "||", "..", "++", "xx", "**", "oo"]

    bar_width = 0.75 / len(speedup_order)
    geo_step = bar_width * 1.6

    x_pos = np.arange(len(traces))
    x_pos_with_gap = np.append(x_pos, [x_pos[-1] + 1.1])
    geo_divider = (x_pos[-1] + 0.375 + x_pos_with_gap[-1] - 0.544) / 2

    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(20, 12), facecolor="white", dpi=120)

    pivot_speedup = speedup_df.pivot_table(index="Trace", columns="Strategy", values="value")
    pivot_speedup = pivot_speedup.reindex(index=traces, columns=speedup_order)
    geo_means_speedup = speedup_df.groupby("Strategy")["value"].apply(safe_gmean)

    for j, strategy in enumerate(speedup_order):
        offset = (j - len(speedup_order) / 2) * bar_width + bar_width / 2
        values = [
            pivot_speedup.loc[t, strategy]
            if t in pivot_speedup.index and strategy in pivot_speedup.columns
            else np.nan
            for t in traces
        ]
        ax1.bar(
            x_pos + offset, values, bar_width,
            label=strategy, color=colors[j], edgecolor="black", hatch=hatches[j], zorder=3,
        )
        if strategy in geo_means_speedup.index and pd.notna(geo_means_speedup[strategy]):
            geo_val = float(geo_means_speedup[strategy])
            geo_offset = (j - len(speedup_order) / 2) * geo_step + geo_step / 2
            ax1.bar(
                x_pos_with_gap[-1] + geo_offset, geo_val, bar_width,
                color=colors[j], edgecolor="black", hatch=hatches[j], zorder=3,
            )
            ax1.text(
                x_pos_with_gap[-1] + geo_offset, geo_val + 0.02,
                f"{geo_val:.2f}", ha="center", va="bottom",
                fontsize=30, fontweight="bold", rotation=90,
            )

    ax1.set_ylabel("Speedup", fontsize=36, labelpad=2)
    ax1.set_xticks(x_pos_with_gap)
    ax1.set_xticklabels([])
    ax1.tick_params(axis="x", length=0)
    ax1.tick_params(axis="y", labelsize=34)
    ax1.grid(axis="y", linestyle="--", alpha=0.7, zorder=0)
    ax1.axvline(x=geo_divider, color="grey", linestyle="--", linewidth=2)
    ax1.axhline(y=1.0, color="red", linestyle=":", linewidth=2, alpha=0.7, zorder=2)
    all_speedup_vals = [v for v in pivot_speedup.values.flatten() if pd.notna(v)]
    ax1.set_ylim(min(all_speedup_vals) - 0.05, max(all_speedup_vals) + 0.1)
    ax1.set_xlim(-0.5, x_pos_with_gap[-1] + 0.67)
    ax1.set_title("(a) Speedup vs Baseline", fontsize=30, pad=5)

    pivot_overhead = overhead_df.pivot_table(index="Trace", columns="Strategy", values="value")
    pivot_overhead = pivot_overhead.reindex(index=traces, columns=overhead_order)
    geo_means_overhead = overhead_df.groupby("Strategy")["value"].apply(safe_gmean)

    for j, strategy in enumerate(overhead_order):
        offset = (j - len(overhead_order) / 2) * bar_width + bar_width / 2
        values = [
            pivot_overhead.loc[t, strategy]
            if t in pivot_overhead.index and strategy in pivot_overhead.columns
            else np.nan
            for t in traces
        ]
        ax2.bar(
            x_pos + offset, values, bar_width,
            label=strategy, color=colors[j] if j < len(colors) else colors[0],
            edgecolor="black", hatch=hatches[j] if j < len(hatches) else hatches[0], zorder=3,
        )
        if strategy in geo_means_overhead.index and pd.notna(geo_means_overhead[strategy]):
            geo_val = float(geo_means_overhead[strategy])
            geo_offset = (j - len(overhead_order) / 2) * geo_step + geo_step / 2
            ax2.bar(
                x_pos_with_gap[-1] + geo_offset, geo_val, bar_width,
                color=colors[j] if j < len(colors) else colors[0],
                edgecolor="black", hatch=hatches[j] if j < len(hatches) else hatches[0], zorder=3,
            )
            ax2.text(
                x_pos_with_gap[-1] + geo_offset, geo_val + 0.01,
                f"{geo_val:.2f}", ha="center", va="bottom",
                fontsize=30, fontweight="bold", rotation=90,
            )

    ax2.set_ylabel("Overhead", fontsize=36, labelpad=2)
    ax2.set_xticks(x_pos_with_gap)
    ax2.set_xticklabels(plot_labels, rotation=45, ha="right", fontsize=34)
    ax2.tick_params(axis="y", labelsize=34)
    ax2.grid(axis="y", linestyle="--", alpha=0.7, zorder=0)
    ax2.axvline(x=geo_divider, color="grey", linestyle="--", linewidth=2)
    ax2.axhline(y=1.0, color="red", linestyle=":", linewidth=2, alpha=0.7, zorder=2)
    all_overhead_vals = [v for v in pivot_overhead.values.flatten() if pd.notna(v)]
    ax2.set_ylim(min(all_overhead_vals) - 0.05, max(all_overhead_vals) + 0.1)
    ax2.set_xlim(-0.5, x_pos_with_gap[-1] + 0.67)
    ax2.set_title("(b) Overhead vs Ideal L1 TLB", fontsize=30, pad=5)

    handles1, labels1 = ax1.get_legend_handles_labels()
    handles2, labels2 = ax2.get_legend_handles_labels()
    all_handles = handles1 + [h for h, lbl in zip(handles2, labels2) if lbl not in labels1]
    all_labels = labels1 + [lbl for lbl in labels2 if lbl not in labels1]

    fig.legend(
        all_handles, all_labels,
        loc="lower center", ncol=4,
        bbox_to_anchor=(0.5, -0.02), fontsize=32, frameon=False,
    )

    fig.tight_layout(rect=[0.02, 0.05, 1, 1])
    output_path = outdir / f"speedup_overhead_{label.lower()}.pdf"
    plt.savefig(output_path, bbox_inches="tight", format="pdf")
    plt.close(fig)
    print(f"  Generated: {output_path.name}")


def generate_size_comparison_10b(df: pd.DataFrame, outdir: Path) -> None:
    print("=== Generating size_comparison ===")

    pairs = [
        ("bfs_newds", "bfs_small", "BFS"),
        ("cc_newds", "cc_small", "CC"),
    ]

    instruction_counts = [100_000_000, 1_000_000_000, 10_000_000_000]
    instruction_labels = ["100M", "1B", "10B"]

    strategy_order = ["Utopia", "ECH", "REVIMAP-64K"]
    colors = plt.cm.Set2(np.linspace(0, 1, len(strategy_order)))
    hatches = ["//", "\\\\", "||"]

    def _map(row):
        config = row["Config"]
        exp = normalize_exp(row["Exp"])
        if config == "base":
            return "Baseline"
        if config == "utopia":
            return "Utopia"
        if config == "ech":
            return "ECH"
        if config == "revimap" and exp == "267":
            return "REVIMAP-64K"
        return None

    fig, axes = plt.subplots(2, 2, figsize=(20, 10), facecolor="white", dpi=120)

    x = np.arange(len(instruction_labels))
    group_bar_width = 0.8 / len(strategy_order)

    all_values = []

    for pair_idx, (newds_name, small_name, display_name) in enumerate(pairs):
        for row_idx, (trace_name, row_label) in enumerate([
            (newds_name, "Regular Input"),
            (small_name, "Small Input"),
        ]):
            ax = axes[row_idx][pair_idx]

            baseline_latencies = []
            for ic in instruction_counts:
                bdata = df[
                    (df["Trace"] == trace_name)
                    & (df["Instruction Count"] == ic)
                    & (df["Config"] == "base")
                ]
                if not bdata.empty and pd.notna(bdata["mmu.total_translation_latency"].iloc[0]):
                    baseline_latencies.append(float(bdata["mmu.total_translation_latency"].iloc[0]))
                else:
                    baseline_latencies.append(np.nan)

            all_bars_info = []
            per_ic_vals = {j: [] for j in range(len(instruction_counts))}

            for i, strategy in enumerate(strategy_order):
                normalized_values = []
                for j, ic in enumerate(instruction_counts):
                    sdata = df[
                        (df["Trace"] == trace_name)
                        & (df["Instruction Count"] == ic)
                        & (~df["Config"].str.contains("virt", case=False, na=False))
                    ].copy()
                    if sdata.empty:
                        normalized_values.append(np.nan)
                        continue
                    sdata["Strategy"] = sdata.apply(_map, axis=1)
                    sdata = sdata[sdata["Strategy"] == strategy]

                    if not sdata.empty:
                        latency = sdata["mmu.total_translation_latency"].iloc[0]
                        if pd.notna(latency) and baseline_latencies[j] > 0 and float(latency) > 0:
                            normalized_values.append(baseline_latencies[j] / float(latency))
                        else:
                            normalized_values.append(np.nan)
                    else:
                        normalized_values.append(np.nan)

                all_values.extend(normalized_values)
                offset = (i - len(strategy_order) / 2) * group_bar_width + group_bar_width / 2
                bars = ax.bar(
                    x + offset, normalized_values, group_bar_width,
                    label=strategy if (pair_idx == 0 and row_idx == 0) else "",
                    color=colors[i], edgecolor="black", hatch=hatches[i], zorder=3,
                )
                for bar, val, j in zip(bars, normalized_values, range(len(instruction_counts))):
                    if val > 0:
                        all_bars_info.append((bar, val, j))
                        per_ic_vals[j].append(val)

            best_per_ic = {j: max(vals) for j, vals in per_ic_vals.items() if vals}
            for bar, val, j in all_bars_info:
                is_best = abs(val - best_per_ic.get(j, float('inf'))) < 1e-6
                ax.text(
                    bar.get_x() + bar.get_width() / 2, val + 0.01,
                    f"{val:.2f}", ha="center", va="bottom",
                    fontsize=36, fontweight="bold" if is_best else "normal", rotation=90,
                )

            subplot_letter = chr(ord('a') + row_idx * 2 + pair_idx)
            ax.set_title(f"({subplot_letter}) {display_name} - {row_label}", fontsize=30, pad=8)
            ax.set_xticks(x)
            if row_idx == 0:
                ax.set_xticklabels([])
                ax.tick_params(axis="x", length=0)
            else:
                ax.set_xticklabels(instruction_labels, fontsize=34)
            ax.tick_params(axis="y", labelsize=34)
            ax.axhline(y=1.0, color="red", linestyle="--", linewidth=1.5, alpha=0.7)
            ax.grid(axis="y", linestyle="--", alpha=0.7, zorder=0)

            if pair_idx != 0:
                ax.tick_params(axis="y", labelleft=False)

    valid_vals = [v for v in all_values if v > 0]
    if not valid_vals:
        plt.close(fig)
        return
    y_min = min(valid_vals) - 0.05
    y_max = max(valid_vals) + 0.35
    for ax in axes.flatten():
        ax.set_ylim(y_min, y_max)

    fig.tight_layout(rect=[0.06, 0.14, 1, 0.97])

    plot_rect_center_y = (0.14 + 0.97) / 2
    fig.text(0.02, plot_rect_center_y, "Speedup over Baseline\n(higher is better)",
             va="center", ha="center", ma="center", rotation="vertical", fontsize=36)
    fig.text(0.5, 0.085, "Instruction Count", ha="center", fontsize=36)

    handles, labels = axes[0][0].get_legend_handles_labels()
    fig.legend(
        handles, labels,
        loc="lower center", ncol=3, fontsize=32,
        bbox_to_anchor=(0.5, -0.005), frameon=False,
    )
    output_path = outdir / "size_comparison.pdf"
    plt.savefig(output_path, bbox_inches="tight", format="pdf")
    plt.close(fig)
    print(f"  Generated: {output_path.name}")


def generate_virt_speedup_10b(df: pd.DataFrame, outdir: Path) -> None:
    print("=== Generating virt_speedup_10b ===")

    virt_data = df[
        (df["Config"].str.contains("virt", case=False, na=False))
        & (~df["Trace"].isin(EXCLUDED_TRACES))
    ].copy()

    if virt_data.empty:
        print("  No data")
        return

    base_virt = virt_data[virt_data["Config"] == "base.virt"]
    trace_max_ic = base_virt.groupby("Trace")["Instruction Count"].max().to_dict()

    rows_to_keep = []
    for _, row in virt_data.iterrows():
        trace = row["Trace"]
        ic = row["Instruction Count"]
        max_ic = trace_max_ic.get(trace)
        if max_ic is not None and ic == max_ic:
            rows_to_keep.append(True)
        else:
            rows_to_keep.append(False)
    data = virt_data[rows_to_keep].copy()

    if data.empty:
        return
    data["Strategy"] = data.apply(map_virt_strategy, axis=1)
    data.dropna(subset=["Strategy"], inplace=True)

    baseline = data[data["Strategy"] == "Baseline Virt"].set_index("Trace")[
        "mmu.total_translation_latency"
    ]

    traces = get_ordered_traces(data["Trace"].unique())
    plot_labels = [rename_trace_for_display(t) for t in traces]
    strategies = [s for s in DEFAULT_VIRT_ORDER if s in data["Strategy"].unique()]

    if not strategies:
        return
    colors = [plt.cm.Set2(i) for i in range(len(strategies))]
    hatches = ["//", "\\\\", "||", ".."]

    fig, ax = plt.subplots(figsize=(20, 8), facecolor="white", dpi=120)
    x_pos = np.arange(len(traces))
    n = len(strategies)
    bar_width = 0.7 / max(1, n)
    geo_step = bar_width * 1.6

    geomeans = []
    for s_idx, strategy in enumerate(strategies):
        values = []
        for trace in traces:
            row = data[(data["Trace"] == trace) & (data["Strategy"] == strategy)]
            base_lat = baseline.get(trace)
            if not row.empty and pd.notna(base_lat) and base_lat > 0:
                lat = row.iloc[0]["mmu.total_translation_latency"]
                if pd.notna(lat) and lat > 0:
                    values.append(base_lat / lat)
                else:
                    values.append(0.0)
            else:
                values.append(0.0)

        valid = [v for v in values if v > 0]
        geo = float(np.exp(np.mean(np.log(valid)))) if valid else 0.0
        geomeans.append(geo)

        offset = (s_idx - (n - 1) / 2) * bar_width
        bars = ax.bar(
            x_pos + offset, values, bar_width,
            label=strategy, color=colors[s_idx], edgecolor="black",
            hatch=hatches[s_idx % len(hatches)], linewidth=1, zorder=3,
        )

    geo_x = x_pos[-1] + 1.1
    for s_idx, (strategy, geo) in enumerate(zip(strategies, geomeans)):
        geo_offset = (s_idx - (n - 1) / 2) * geo_step
        ax.bar(
            geo_x + geo_offset, geo, bar_width,
            color=colors[s_idx], edgecolor="black",
            hatch=hatches[s_idx % len(hatches)], linewidth=1, zorder=3,
        )
        ax.text(
            geo_x + geo_offset, geo + 0.01,
            f"{geo:.2f}",
            ha="center", va="bottom",
            fontsize=30, fontweight="bold", rotation=90,
        )

    plot_labels_with_geo = plot_labels + ["GeoMean"]
    all_x = list(x_pos) + [geo_x]

    trace_right_edge = x_pos[-1] + ((n - 1) / 2) * bar_width + bar_width / 2
    geo_left_edge = geo_x - ((n - 1) / 2) * geo_step - bar_width / 2
    sep_x = (trace_right_edge + geo_left_edge) / 2
    ax.axvline(sep_x, color="gray", linestyle="--", linewidth=1.5, zorder=1)

    ax.axhline(1.0, color="black", linestyle="-", linewidth=1.5, zorder=1)
    ax.set_ylabel("Speedup over Baseline Virt", fontsize=36, labelpad=2)
    ax.set_xticks(all_x)
    ax.set_xticklabels(plot_labels_with_geo, rotation=45, ha="right", fontsize=34)
    ax.tick_params(axis="y", labelsize=34)
    ax.grid(axis="y", linestyle="--", alpha=0.7, zorder=0)
    ax.set_xlim(-0.5, geo_x + 0.67)

    speedup_vals = []
    for strategy in strategies:
        for trace in traces:
            row = data[(data["Trace"] == trace) & (data["Strategy"] == strategy)]
            base_lat = baseline.get(trace)
            if not row.empty and pd.notna(base_lat) and base_lat > 0:
                lat = row.iloc[0]["mmu.total_translation_latency"]
                if pd.notna(lat) and lat > 0:
                    speedup_vals.append(base_lat / lat)
    speedup_vals.extend(geomeans)
    if speedup_vals:
        ymin, ymax = smart_ylim(speedup_vals)
        ax.set_ylim(ymin, ymax)

    handles, labels = ax.get_legend_handles_labels()
    fig.legend(
        handles, labels,
        loc="lower center", ncol=len(strategies),
        bbox_to_anchor=(0.5, -0.02), fontsize=30, frameon=False,
    )

    fig.tight_layout(rect=[0.02, 0.05, 1, 1])
    output_path = outdir / "virt_speedup_10b.pdf"
    plt.savefig(output_path, bbox_inches="tight", format="pdf")
    plt.close(fig)
    print(f"  Generated: {output_path.name}")


def generate_combined_faults_and_translations(df: pd.DataFrame, outdir: Path) -> None:
    print("=== Generating combined_page_faults_and_translations ===")
    instruction_count = 10_000_000_000

    data = df[
        (df["Instruction Count"] == instruction_count)
        & (df["Config"] == "revimap")
        & (df["Exp"] == "267")
        & (~df["Trace"].isin(EXCLUDED_TRACES))
    ].copy()

    if data.empty:
        print("  No data")
        return

    traces = get_ordered_traces(data["Trace"].unique())
    plot_labels = [rename_trace_for_display(t) for t in traces]

    page_tables = [
        ("radix48", "Legacy"),
        ("radix55", "Performance"),
        ("hashed64", "Security"),
    ]

    translation_cols = {
        "radix48": "radix48.radix48_num_translations",
        "radix55": "radix55.radix55_num_translations",
        "hashed64": "hashed64.hashed64_num_translations",
    }

    fault_cols = {
        "radix48": "radix48.page_faults",
        "radix55": "radix55.page_faults",
        "hashed64": "hashed64.hashed64_page_faults",
    }

    pt_colors = [plt.cm.Set2(0), plt.cm.Set2(1), plt.cm.Set2(2)]
    pt_hatches = ["//", "\\\\", "||"]

    modes = [
        ("Translation Distribution (%)", translation_cols),
        ("Page Fault Distribution (%)", fault_cols),
    ]

    fig, axes = plt.subplots(2, 1, figsize=(20, 9), facecolor="white", dpi=120)
    x_pos = np.arange(len(traces))
    bar_width = 0.6

    for ax, (subtitle, col_map) in zip(axes, modes):
        bottoms = np.zeros(len(traces))

        for pt_idx, (pt_key, pt_label) in enumerate(page_tables):
            col = col_map[pt_key]
            values = []
            for trace in traces:
                trace_df = data[data["Trace"] == trace]
                if trace_df.empty or col not in trace_df.columns:
                    values.append(0.0)
                    continue
                val = trace_df.iloc[0][col]
                values.append(float(val) if pd.notna(val) else 0.0)
            values = np.array(values, dtype=float)

            totals = np.zeros(len(traces))
            for t_idx, trace in enumerate(traces):
                trace_df = data[data["Trace"] == trace]
                if trace_df.empty:
                    continue
                row = trace_df.iloc[0]
                for pk, _ in page_tables:
                    c = col_map[pk]
                    v = row.get(c)
                    if pd.notna(v):
                        totals[t_idx] += float(v)

            percentages = np.array([
                (v / t * 100) if t > 0 else 0.0 for v, t in zip(values, totals)
            ])

            bars = ax.bar(
                x_pos, percentages, bar_width, bottom=bottoms,
                label=pt_label, color=pt_colors[pt_idx], edgecolor="black",
                hatch=pt_hatches[pt_idx], linewidth=1, zorder=3,
            )

            for bar, pct, bot in zip(bars, percentages, bottoms):
                if pct >= 12:
                    import matplotlib.patheffects as pe
                    ax.text(
                        bar.get_x() + bar.get_width() / 2,
                        bot + pct / 2,
                        f"{pct:.0f}%",
                        ha="center", va="center",
                        fontsize=26, fontweight="bold",
                        color="white",
                        path_effects=[
                            pe.withStroke(linewidth=3, foreground="black"),
                        ],
                    )

            bottoms += percentages

        ax.set_title(subtitle, fontsize=34, pad=8)
        ax.set_xticks(x_pos)
        ax.tick_params(axis="y", labelsize=32)
        ax.set_ylim(0, 105)
        ax.grid(axis="y", linestyle="--", alpha=0.7, zorder=0)
        ax.set_xlim(-0.5, x_pos[-1] + 0.5)

        if ax is axes[0]:
            ax.set_xticklabels([])
            ax.tick_params(axis="x", length=0)
        else:
            ax.set_xticklabels(plot_labels, rotation=45, ha="right", fontsize=34)

    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(
        handles, labels,
        loc="lower center", ncol=3, fontsize=32,
        bbox_to_anchor=(0.5, -0.02), frameon=False,
    )

    fig.subplots_adjust(hspace=0.05)
    fig.tight_layout(rect=[0.02, 0.05, 1, 1])
    output_path = outdir / "combined_page_faults_and_translations.pdf"
    plt.savefig(output_path, bbox_inches="tight", format="pdf")
    plt.close(fig)
    print(f"  Generated: {output_path.name}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate the four main-text simulator figures from the supplied paper CSV.")
    parser.add_argument("--figure", choices=("all", "native", "size", "segments", "virt"), default="all",
                        help="select one figure (default: all four)")
    parser.add_argument("--csv", type=Path, default=ROOT / "results.csv", help="input results CSV")
    parser.add_argument("--outdir", type=Path, default=ROOT / "figures",
                        help="PDF output directory (default: simulator_ae/figures)")
    args = parser.parse_args()
    df = pd.read_csv(args.csv, dtype={"Exp": "string"})
    df["Exp"] = df["Exp"].map(normalize_exp)
    key = ["Instruction Count", "Trace", "Config", "Exp"]
    if df.duplicated(key).any():
        raise ValueError("The paper CSV contains duplicate workload/configuration intervals")
    args.outdir.mkdir(parents=True, exist_ok=True)
    if args.figure in ("all", "native"):
        generate_speedup_overhead(df, args.outdir, 10_000_000_000)
    if args.figure in ("all", "size"):
        generate_size_comparison_10b(df, args.outdir)
    if args.figure in ("all", "segments"):
        generate_combined_faults_and_translations(df, args.outdir)
    if args.figure in ("all", "virt"):
        generate_virt_speedup_10b(df, args.outdir)
    print(f"Output directory: {args.outdir.resolve()}")


if __name__ == "__main__":
    main()
