"""Creator advice page: pick a channel, see its typical video, the 3 changes most worth trying in the next one, and how
often this kind of advice held up when we tested it on videos the model had not seen.

Reads the files src/model/export_model.py writes to dashboard/model/channel_* (no BigQuery at runtime).

Predicted view counts are deliberately not shown: every channel's newest videos beat the model's time trend
(assumption 8 in docs/MODELING_ASSUMPTIONS.md), so a predicted level would run low. Changes are shown relative to the
channel's own typical video instead, which the trend does not affect.

Run: streamlit run dashboard/app.py
"""
import json
import os

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import streamlit as st

MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model")
RED, GREY, PINK, DARK = "#E62117", "#9E9E9E", "#F7B5B9", "#282828"
DEMO_CHANNEL = "First We Feast"

st.set_page_config(page_title="What to try in your next video", layout="wide")


@st.cache_data
def load():
    df_advice = pd.read_csv(os.path.join(MODEL_DIR, "channel_advice.csv"))
    df_coefficients = pd.read_csv(os.path.join(MODEL_DIR, "channel_coefficients.csv"))
    df_typical = pd.read_csv(os.path.join(MODEL_DIR, "channel_typical_video.csv"))
    df_features = pd.read_csv(os.path.join(MODEL_DIR, "channel_features.csv"), index_col="feature")
    df_range = pd.read_csv(os.path.join(MODEL_DIR, "channel_feature_range.csv"))
    info = json.load(open(os.path.join(MODEL_DIR, "channel_model_info.json")))
    return df_advice, df_coefficients, df_typical, df_features, df_range, info


def describe(feature, value):
    """A feature value in the creator's units: minutes for length, characters for title length, 0-4 or yes/no for traits."""
    if feature == "log2_duration":
        return f"{2 ** value / 60:.1f} min"
    if feature == "title_length":
        return f"{value:.0f} characters"
    if df_features.loc[feature, "kind"] == "trait_binary":
        return "yes" if value >= 0.5 else "no"
    return f"{value:.0f} of 4"


df_advice, df_coefficients, df_typical, df_features, df_range, info = load()
backtest = info["backtest"]

st.title("What to try in your next video")
st.caption("Based on your own past long-form videos: the changes that went with more views at day 7 on your channel. "
           f"{info['channels']} channels, {info['videos']:,} videos, data frozen on {info['freeze_date']}.")

channel_titles = sorted(df_typical["channel_title"])
channel_title = st.sidebar.selectbox("Channel", channel_titles,
                                     index=channel_titles.index(DEMO_CHANNEL) if DEMO_CHANNEL in channel_titles else 0)
typical = df_typical[df_typical["channel_title"] == channel_title].iloc[0]
channel_id = typical["channel_id"]
df_channel_advice = df_advice[df_advice["channel_id"] == channel_id].sort_values("rank")
df_channel_coefficients = df_coefficients[df_coefficients["channel_id"] == channel_id].set_index("feature")
df_channel_range = df_range[df_range["channel_id"] == channel_id].set_index("feature")

st.sidebar.markdown(f"**{int(typical['videos'])} videos** in the model")
st.sidebar.markdown("How to read this page: each suggestion is one step away from your typical video (one trait point, "
                    "switching a yes/no trait, or doubling the length). The % is how much more (or less) your videos "
                    "with that step got at day 7, other things equal. It is a pattern in your past videos, not a guarantee.")

col_typical, col_recent, col_length = st.columns(3)
col_typical.metric("Your typical video: views at day 7", f"{np.expm1(typical['median_log_views_day7']):,.0f}")
col_recent.metric(f"Your last {info['recent_videos']} videos: views at day 7",
                  f"{np.expm1(typical['recent_median_log_views_day7']):,.0f}")
col_length.metric("Typical length", describe("log2_duration", typical["log2_duration"]))

st.header("3 things to try")
if df_channel_advice.empty:
    st.info("No feature varies enough on this channel to give advice yet.")
cards = st.columns(3)
for card, (_, row) in zip(cards, df_channel_advice.iterrows()):
    feature = row["feature"]
    step = df_features.loc[feature, "step"]
    sign = 1 if row["direction"] == "more" else -1
    now = typical[feature]
    if df_features.loc[feature, "kind"].startswith("trait"):
        target = min(max(round(now) + sign * step, 0), 4 if df_features.loc[feature, "kind"] == "trait" else 1)
    elif feature == "log2_duration":
        target = min(now + sign * step, np.log2(30 * 60))
    else:
        target = now + sign * step
    with card:
        if feature == "log2_duration":
            name = "Longer videos" if sign > 0 else "Shorter videos"
        elif feature == "title_length":
            name = "Longer titles" if sign > 0 else "Shorter titles"
        else:
            name = f"{row['direction'].capitalize()} {row['label'].lower()}"
        st.subheader(f"{row['rank']}. {name}")
        st.markdown(f"**{row['pct_change_per_step']:+.0f}%** views at day 7 per step")
        st.markdown(f"Your typical video: **{describe(feature, now)}** → try **{describe(feature, target)}**")
        definition = df_features.loc[feature, "definition"]
        if isinstance(definition, str) and definition:
            st.caption(definition)
        if df_features.loc[feature, "triage"] == "recalibrate":
            st.caption("The AI's score for this trait agreed with human taggers only roughly: treat the size as a rough guide.")

st.header("Try it")
st.caption("Move the three suggested features; the estimate is the change against your typical video, from your channel's model.")
total_log_change = 0.0
sliders = st.columns(3)
for slider_column, (_, row) in zip(sliders, df_channel_advice.iterrows()):
    feature = row["feature"]
    kind = df_features.loc[feature, "kind"]
    slope = df_channel_coefficients.loc[feature, "slope_per_unit"]
    now = float(typical[feature])
    with slider_column:
        if feature == "log2_duration":
            low_minutes = max(3.0, 2 ** df_channel_range.loc[feature, "low"] / 60)
            high_minutes = min(30.0, 2 ** df_channel_range.loc[feature, "high"] / 60)
            minutes = st.slider(row["label"].replace(" (doubled)", " (minutes)"), round(min(low_minutes, 2 ** now / 60), 1),
                                round(max(high_minutes, 2 ** now / 60), 1), round(2 ** now / 60, 1), 0.5)
            new_value = np.log2(minutes * 60)
        elif kind == "trait":
            new_value = st.slider(row["label"] + " (0-4)", 0, 4, int(round(now)))
        elif kind == "trait_binary":
            new_value = 1.0 if st.toggle(row["label"], value=now >= 0.5) else 0.0
        else:
            new_value = st.slider(row["label"], float(df_channel_range.loc[feature, "low"]),
                                  float(df_channel_range.loc[feature, "high"]), now)
    total_log_change += slope * (new_value - now)

st.metric("Estimated views at day 7 compared with your typical video", f"{round(np.expm1(total_log_change) * 100):+d}%" if round(np.expm1(total_log_change) * 100) != 0 else "no change")

st.header("How sure we are")
col_direction, col_gap, col_explained = st.columns(3)
col_direction.metric("Advice that pointed the right way on later videos",
                     f"{backtest['newest 20%_right_share'] * 100:.0f}%",
                     f"{(backtest['newest 20%_right_share'] - backtest['newest 20%_random_right_share']) * 100:+.0f} points vs random advice",
                     help="Each channel's model learned from its oldest 80% of videos and suggested 3 changes; we checked whether "
                          "those features went with more views among its newest 20%. Random suggestions score about 50%.")
col_gap.metric("Views gap, middle channel", f"{backtest['newest 20%_gap_median_pct']:+.0f}%",
               help="Among the newest 20% of each channel's videos, those that followed the advice more closely got this many "
                    "more views at day 7 than those that followed it less (middle channel).")
col_explained.metric("Share of view differences explained, middle channel",
                     f"{backtest['newest 20%_median_channel_share_explained'] * 100:.0f}%",
                     help="Most of what makes one video beat another is not in our features (topic timing, thumbnails, luck). "
                          "The advice is a nudge, not a formula.")
st.caption("The model finds patterns in your past videos; it cannot prove that a change causes more views. "
           "Try one change at a time and compare with your recent videos.")

with st.expander("Everything the model learned about your channel"):
    df_show = df_channel_coefficients[df_channel_coefficients["varies_on_channel"]].join(df_features[["actionability", "rough_tag"]])
    df_show = df_show[df_show["actionability"] != "fixed"]
    df_show = df_show.reindex(df_show["pct_change_per_step"].abs().sort_values(ascending=False).index).head(15)[::-1]
    fig, ax = plt.subplots(figsize=(8, 5))
    colors = [RED if feature in df_channel_advice["feature"].values else PINK if df_show.loc[feature, "actionability"] == "abstract" else GREY
              for feature in df_show.index]
    ax.barh([label + (" ★" if rough else "") for label, rough in zip(df_show["label"], df_show["rough_tag"])],
            df_show["pct_change_per_step"], color=colors)
    ax.axvline(0, color=DARK, linewidth=0.8)
    ax.set_xlabel("% views at day 7 per step")
    for side in ["top", "right"]:
        ax.spines[side].set_visible(False)
    st.pyplot(fig)
    st.caption("The 15 largest features you could change. Red = suggested above. Grey = something you can change. "
               "Pink = changeable but vague and hard to tag, so read it loosely. ★ = the AI tags this trait unreliably. "
               "Suggestions only come from reliably tagged traits plus length and title length, and never from a feature "
               "already at the end of its scale on your typical video. Fixed features (subject matter, genre, upload date, "
               "legal labels) stay in the model as controls but aren't shown.")

with st.expander("The 105 features the model looks at"):
    df_actionable = df_features[df_features["actionability"] == "actionable"]
    df_abstract = df_features[df_features["actionability"] == "abstract"]
    df_fixed = df_features[df_features["actionability"] == "fixed"]
    col_actionable, col_abstract, col_fixed = st.columns(3)
    col_actionable.markdown(f"**You can change ({len(df_actionable)})**  \n"
                            + ", ".join(label + (" ★" if rough else "") for label, rough in zip(df_actionable["label"], df_actionable["rough_tag"])))
    col_abstract.markdown(f"**Changeable but vague, hard to tag ({len(df_abstract)})**  \n" + ", ".join(df_abstract["label"]))
    col_fixed.markdown(f"**Fixed, kept as controls ({len(df_fixed)})**  \n" + ", ".join(df_fixed["label"]))
    st.caption("★ = a concrete trait the AI's tags disagreed with human tags on, in a check of 23 hand-tagged videos.")
