"""Charts for the final deck and report (docs/figures/final_*.png), from the mart table's CSV copy and the cached daily
panel in data/model/ (run src/model/build_dataset.py and notebooks/15_channel_advice.ipynb first).

    python deck/make_figures.py [example channel title]

Also prints the numbers the deck quotes (example channel's suggestions and checks, backtest counts) so the slides can
be checked against them."""
import os
import sys

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

REPO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path.insert(0, os.path.join(REPO, "src", "model"))
import build_dataset as bd  # noqa: E402
import channel_model as cm  # noqa: E402
import growth_curve  # noqa: E402

FIG_DIR = os.path.join(REPO, "docs", "figures")
RED, DARK, GREY, LIGHT, GREEN = "#E8231E", "#282828", "#9E9E9E", "#E6E6E6", "#2E7D32"
EXAMPLE_CHANNEL = sys.argv[1] if len(sys.argv) > 1 else "Hasan Minhaj"

plt.rcParams.update({"font.size": 12, "axes.spines.top": False, "axes.spines.right": False, "axes.edgecolor": DARK,
                     "axes.labelcolor": DARK, "xtick.color": DARK, "ytick.color": DARK, "font.family": "DejaVu Sans"})


def save(fig, name):
    fig.savefig(os.path.join(FIG_DIR, name), dpi=200, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    print("wrote", name)


summary = pd.read_csv(os.path.join(bd.DATA_DIR, "notebook15_summary.csv")).iloc[0]
spec = {"kind": summary["spec_kind"], "alpha": float(summary["spec_alpha"]), "free_time": str(summary.get("spec_free_time")) == "True"}
df_mart = pd.read_csv(bd.MART_CSV).sort_values(["channel_id", "published_at"]).reset_index(drop=True)
features = bd.feature_columns(df_mart)
df_info = bd.feature_info(features)
df_panel = pd.read_parquet(os.path.join(bd.DATA_DIR, f"panel_long_form_{summary['freeze_date']}.parquet"))

# 1. Growth curve, and one video moved back to day 7
curve = growth_curve.GrowthCurve().fit(growth_curve.build_pairs(df_panel))
ages = np.arange(1, 366)
multiple = np.exp(curve.G(ages) - curve.G([7])[0])
df_estimated = df_mart[(df_mart["day7_source"] == "estimated") & df_mart["snapshot_age_days"].between(40, 70)]
counts = df_panel[df_panel["video_id"].isin(df_estimated["video_id"])].groupby("video_id").size()
example_video = df_estimated[df_estimated["video_id"].isin(counts[counts >= 20].index)].iloc[0]
df_video_panel = df_panel[df_panel["video_id"] == example_video["video_id"]].sort_values("age_days")

fig, (ax_curve, ax_video) = plt.subplots(1, 2, figsize=(13, 4.6))
ax_curve.plot(ages, multiple, color=RED, linewidth=2.5)
ax_curve.axhline(1, color=GREY, linewidth=0.8, linestyle=":")
ax_curve.axvline(7, color=GREY, linewidth=0.8, linestyle=":")
ax_curve.set_xscale("log")
ax_curve.set_xticks([1, 3, 7, 14, 30, 90, 180, 365], ["1", "3", "7", "14", "30", "90", "180", "365"])
ax_curve.set_xlabel("Video age (days)")
ax_curve.set_ylabel("Views as a multiple of day-7 views")
ax_curve.set_title("One growth curve for every long-form video", loc="left", fontsize=13, color=DARK)
for age, offset in [[1, (10, 4)], [30, (-20, 14)], [180, (-120, 6)]]:
    value = np.exp(curve.G([age])[0] - curve.G([7])[0])
    ax_curve.plot([age], [value], "o", color=RED, markersize=6)
    ax_curve.annotate(f"day {age}: x{value:.2f}", (age, value), textcoords="offset points", xytext=offset, fontsize=11, color=DARK)

first_age = example_video["snapshot_age_days"]
day7_views = np.expm1(example_video["log_views_day7"])
ax_video.plot(df_video_panel["age_days"], df_video_panel["view_count"], "o", color=DARK, markersize=4, label="recorded daily snapshots")
back_ages = np.arange(7, first_age + 1)
ax_video.plot(back_ages, np.expm1(curve.shift(np.full(len(back_ages), example_video["log_views_at_snapshot"]),
                                              np.full(len(back_ages), first_age), back_ages, [example_video["channel_id"]] * len(back_ages))),
              "--", color=RED, linewidth=2, label="growth curve, moved back")
ax_video.plot([7], [day7_views], "*", color=RED, markersize=18, label=f"estimated day-7 views: {day7_views:,.0f}")
ax_video.set_xlim(0, df_video_panel["age_days"].max() + 3)
ax_video.set_xlabel("Video age (days)")
ax_video.set_ylabel("Views")
ax_video.yaxis.set_major_formatter(plt.FuncFormatter(lambda value, _: f"{value / 1000:,.0f}K" if value < 1e6 else f"{value / 1e6:.1f}M"))
ax_video.set_title(f"Example: first recorded at day {first_age:.0f}", loc="left", fontsize=13, color=DARK)
ax_video.legend(frameon=False, fontsize=10, loc="lower right")
save(fig, "final_growth_curve.png")
print("example video:", example_video["channel_title"], "|", example_video["title"], "| first age", first_age, "| day7", round(day7_views))
print("curve multiples: day1", round(multiple[0], 2), "day30", round(multiple[29], 2), "day180", round(multiple[179], 2))

# 2. One channel's ridge: what it learned (all videos), top 3 in red
channel_rows = df_mart["channel_title"] == EXAMPLE_CHANNEL
spread_all = cm.pooled_spread(df_mart[features], df_mart["channel_id"])
fit = cm.fit_channel(df_mart.loc[channel_rows, features], df_mart.loc[channel_rows, cm.TARGET], spread_all, spec)
lift, options = cm.pick_advice(fit["slope"], df_mart.loc[channel_rows, features], df_info)
per_step = (fit["slope"][options] * df_info.loc[options, "step"]).astype(float)
top = per_step.reindex(per_step.abs().sort_values(ascending=False).index).head(12)[::-1]
fig, ax = plt.subplots(figsize=(9, 5))
typical_values = df_mart.loc[channel_rows, features].median()
bar_labels = []
for feature in top.index:
    label = df_info.loc[feature, "label"]
    limits = cm.SCALE_LIMITS.get(df_info.loc[feature, "kind"])
    if feature not in lift.index and limits and top[feature] > 0 and typical_values[feature] >= limits[1]:
        label += f"  (already {limits[1]:.0f} of {limits[1]:.0f})"
    if feature not in lift.index and limits and top[feature] < 0 and typical_values[feature] <= limits[0]:
        label += "  (already 0)"
    bar_labels.append(label)
ax.barh(bar_labels, np.expm1(top) * 100,
        color=[RED if feature in lift.index else GREY for feature in top.index])
ax.axvline(0, color=DARK, linewidth=0.8)
ax.set_xlabel("% views at day 7 per step (one trait point, or double the length)")
ax.set_title(f"{EXAMPLE_CHANNEL}: what its own videos say (red = the 3 suggestions)", loc="left", fontsize=13, color=DARK)
save(fig, "final_ridge_example.png")
print("example channel videos:", int(channel_rows.sum()), "| advice:", {df_info.loc[f, "label"]: round(float(np.expm1(v) * 100), 1) for f, v in lift.items()})
skipped = [df_info.loc[f, "label"] for f in per_step.reindex(per_step.abs().sort_values(ascending=False).index).index[:6] if f not in lift.index]
print("large but not suggested (scale end):", skipped)

# 3. Backtest design: which videos each check learns from and is tested on
fig, ax = plt.subplots(figsize=(12, 3.8))
designs = [["Newest 20%", [[0.8, 1.0]]], ["Three periods: 1", [[0.5, 0.7]]], ["Three periods: 2", [[0.7, 0.85]]], ["Three periods: 3", [[0.85, 1.0]]]]
for row, (name, windows) in enumerate(designs[::-1]):
    lo, hi = windows[0]
    ax.barh(row, lo, color=GREY, height=0.55)
    ax.barh(row, hi - lo, left=lo, color=RED, height=0.55)
    ax.text(lo / 2, row, f"learn: oldest {lo * 100:.0f}%", ha="center", va="center", color="white", fontsize=11, fontweight="bold")
    ax.text(lo + (hi - lo) / 2, row, f"test\n{lo * 100:.0f}-{hi * 100:.0f}%", ha="center", va="center", color="white", fontsize=9.5,
            fontweight="bold")
    if hi < 1:
        ax.barh(row, 1 - hi, left=hi, color=LIGHT, height=0.55)
        ax.text(hi + (1 - hi) / 2, row, "not used", ha="center", va="center", color=GREY, fontsize=9.5)
ax.set_yticks(range(len(designs)), [name for name, _ in designs[::-1]])
ax.set_xticks([0, 0.5, 0.7, 0.8, 0.85, 1.0], ["oldest video", "50%", "70%", "80%", "85%", "newest video"])
ax.set_xlim(0, 1)
ax.spines["left"].set_visible(False)
ax.tick_params(axis="y", length=0)
ax.set_title("Each channel's videos in upload order; every check refits the model on the grey part only", loc="left", fontsize=13, color=DARK)
save(fig, "final_backtest_design.png")

# 4. Right direction for the example channel: learn on its oldest 80%, check on its newest 20%
rank = cm.timeline_rank(df_mart)
train, test = rank <= 0.8, rank > 0.8
spread_train = cm.pooled_spread(df_mart.loc[train, features], df_mart.loc[train, "channel_id"])
old, new = train & channel_rows, test & channel_rows
fit_old = cm.fit_channel(df_mart.loc[old, features], df_mart.loc[old, cm.TARGET], spread_train, spec)
lift_old, _ = cm.pick_advice(fit_old["slope"], df_mart.loc[old, features], df_info)
y_new = df_mart.loc[new, cm.TARGET]
fig, axes = plt.subplots(1, len(lift_old), figsize=(5.2 * len(lift_old), 4.4), sharey=True)
for ax, feature in zip(np.atleast_1d(axes), lift_old.index):
    x_new = df_mart.loc[new, feature]
    x_plot = 2 ** x_new / 60 if feature == "log2_duration" else x_new
    jitter = np.random.default_rng(0).uniform(-0.12, 0.12, len(x_plot)) if feature != "log2_duration" else 0
    correlation = np.corrcoef(x_new, y_new)[0, 1]
    right = np.sign(correlation) == np.sign(lift_old[feature])
    ax.scatter(x_plot + jitter, np.expm1(y_new), color=DARK, s=22, alpha=0.75)
    slope, intercept = np.polyfit(x_new, y_new, 1)
    x_line = np.linspace(x_new.min(), x_new.max(), 20)
    ax.plot(2 ** x_line / 60 if feature == "log2_duration" else x_line, np.expm1(intercept + slope * x_line),
            color=GREEN if right else RED, linewidth=2.5)
    ax.set_yscale("log")
    if feature != "log2_duration":
        ax.set_xticks(range(int(x_new.min()), int(x_new.max()) + 1))
    ax.set_xlabel("Length (minutes)" if feature == "log2_duration" else f"{df_info.loc[feature, 'label']} (0-4)")
    direction = "more" if lift_old[feature] > 0 else "less"
    verdict = ("RIGHT (barely)" if abs(correlation) < 0.05 else "RIGHT") if right else "WRONG"
    ax.set_title(f"Said: {direction} {df_info.loc[feature, 'label'].lower().replace(' (doubled)', '')}\nnewest videos: r = {correlation:+.2f}, {verdict}",
                 loc="left", fontsize=11.5, color=GREEN if right else RED)
    print("check:", df_info.loc[feature, "label"], direction, "r =", round(correlation, 2), "right" if right else "wrong")
np.atleast_1d(axes)[0].set_ylabel("Views at day 7 (log scale)")
np.atleast_1d(axes)[0].yaxis.set_major_formatter(plt.FuncFormatter(lambda value, _: f"{value / 1000:,.0f}K" if value < 1e6 else f"{value / 1e6:.0f}M"))
np.atleast_1d(axes)[0].yaxis.set_minor_formatter(plt.NullFormatter())
np.atleast_1d(axes)[0].set_yticks([3e5, 1e6, 3e6])
save(fig, "final_right_direction_example.png")
print("example newest-20% test videos:", int(new.sum()), "| trained on", int(old.sum()))

# 5. Results: right direction vs random, by backtest
newest = cm.backtest(df_mart, features, df_info, spec, cm.FINAL_SPLITS)
periods = cm.backtest(df_mart, features, df_info, spec, cm.PERIOD_SPLITS)
df_pooled = pd.concat([newest["suggestions"], periods["suggestions"]])
df_pooled_random = pd.concat([newest["random_suggestions"], periods["random_suggestions"]])
rows = []
for name, df_suggestions, df_random in [["Newest 20%", newest["suggestions"], newest["random_suggestions"]],
                                        ["Three periods", periods["suggestions"], periods["random_suggestions"]],
                                        ["Both pooled", df_pooled, df_pooled_random]]:
    by_draw = df_random.groupby("draw")["right"].mean()
    rows.append({"backtest": name, "checked": len(df_suggestions), "right": df_suggestions["right"].sum(),
                 "right_share": df_suggestions["right"].mean(), "random": by_draw.mean(), "random_low": by_draw.min(), "random_high": by_draw.max()})
df_results = pd.DataFrame(rows)
print(df_results.round(3).to_string())
fig, ax = plt.subplots(figsize=(9, 4.6))
positions = np.arange(len(df_results))
ax.bar(positions - 0.2, df_results["right_share"] * 100, width=0.38, color=RED, label="our top-3 advice")
ax.bar(positions + 0.2, df_results["random"] * 100, width=0.38, color=GREY, label="3 random changes (range over 10 draws)",
       yerr=[(df_results["random"] - df_results["random_low"]) * 100, (df_results["random_high"] - df_results["random"]) * 100],
       capsize=5, ecolor=DARK)
for position, row in zip(positions, df_results.itertuples()):
    ax.text(position - 0.2, row.right_share * 100 + 1.5, f"{row.right_share * 100:.0f}%\n({row.right} of {row.checked})", ha="center",
            fontsize=10.5, color=DARK)
ax.axhline(50, color=DARK, linewidth=0.8, linestyle=":")
ax.set_xticks(positions, df_results["backtest"])
ax.set_ylim(0, 85)
ax.set_ylabel("Suggestions pointing the right way (%)")
ax.legend(frameon=False, loc="upper right", fontsize=10)
save(fig, "final_right_direction_results.png")
df_results.to_csv(os.path.join(bd.DATA_DIR, "final_right_direction_results.csv"), index=False)
