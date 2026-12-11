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
import plotly.graph_objects as go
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


LEG_COLORS = ["#1F6FEB", "#F28C28", "#8E44AD"]


def landscape(settings):
    """3-D picture of the model around the typical video: the first two features are the floor, height is predicted views
    against the typical video, and the third feature lifts or lowers the whole surface. The path from the grey dot to
    the red one shows what each feature adds. Everything is an exact slice of the channel's model."""
    first, second, third = settings
    surface = first["grid_change"][None, :] + second["grid_change"][:, None]
    z_low = np.expm1(sum(setting["grid_change"].min() for setting in settings)) * 100
    z_high = np.expm1(sum(setting["grid_change"].max() for setting in settings)) * 100
    z_pad = (z_high - z_low) * 0.12
    fig = go.Figure()
    fig.add_surface(x=first["grid"], y=second["grid"], z=np.expm1(surface) * 100, opacity=0.55, showscale=False,
                    colorscale=[[0, "#F2F2F2"], [1, "#9E9E9E"]], hoverinfo="skip",
                    contours={"x": {"show": True, "color": "white"}, "y": {"show": True, "color": "white"}})
    if abs(third["change"]) > 0.001:
        fig.add_surface(x=first["grid"], y=second["grid"], z=np.expm1(surface + third["change"]) * 100, opacity=0.45,
                        showscale=False, colorscale=[[0, "#FFB3B3"], [1, "#E62117"]], hoverinfo="skip")
    point = [first["start"], second["start"], 0.0]
    fig.add_scatter3d(x=[point[0]], y=[point[1]], z=[0], mode="markers+text", marker={"size": 7, "color": "#6A6A6A"},
                      text=["typical video"], textposition="bottom center", textfont={"size": 13, "color": "#595959"}, hoverinfo="skip")
    log_change = 0.0
    for position, setting in enumerate(settings):
        if abs(setting["change"]) < 0.001:
            continue
        log_change += setting["change"]
        end = point.copy()
        if position < 2:
            end[position] = setting["shown"]
        # A straight leg would cut under the curved surface, so the leg is drawn through the model's own values.
        share = np.linspace(0, 1, 20)
        leg_x, leg_y = point[0] + (end[0] - point[0]) * share, point[1] + (end[1] - point[1]) * share
        before = log_change - setting["change"]
        if position < 2:
            values = leg_x if position == 0 else leg_y
            leg_z = np.expm1(before + np.interp(values, setting["grid"], setting["grid_change"])) * 100
        else:
            leg_z = np.linspace(point[2], np.expm1(log_change) * 100, 20)
        end[2] = np.expm1(log_change) * 100
        fig.add_scatter3d(x=leg_x, y=leg_y, z=leg_z, mode="lines", line={"width": 11, "color": LEG_COLORS[position]}, hoverinfo="skip")
        fig.add_scatter3d(x=[leg_x[10]], y=[leg_y[10]], z=[leg_z[10]], mode="text",
                          text=[f"<b>{np.expm1(setting['change']) * 100:+.0f}%</b>"],
                          textposition="middle left" if position == 2 else "bottom center", textfont={"size": 16, "color": LEG_COLORS[position]}, hoverinfo="skip")
        point = end
    if log_change or point[2]:
        fig.add_scatter3d(x=[point[0]], y=[point[1]], z=[point[2]], mode="markers+text", marker={"size": 10, "color": RED},
                          text=[f"<b>{np.expm1(log_change) * 100:+.0f}%</b>"], textposition="top center",
                          textfont={"size": 22, "color": RED}, hoverinfo="skip")
    axis = {"backgroundcolor": "white", "gridcolor": "#E3E3E3", "zeroline": False}
    fig.update_layout(scene={"xaxis": {"title": first["label"], **axis}, "yaxis": {"title": second["label"], **axis},
                             "zaxis": {"title": "Views vs typical", "range": [z_low - z_pad, z_high + z_pad], "ticksuffix": "%", **axis},
                             "aspectratio": {"x": 1.3, "y": 1.1, "z": 0.85},
                             "camera": {"eye": {"x": -1.0, "y": -1.75, "z": 0.8}, "center": {"x": 0, "y": 0, "z": -0.18}}},
                      margin={"l": 0, "r": 0, "t": 0, "b": 0}, height=520, showlegend=False, uirevision="keep")
    return fig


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
st.caption("Move a slider and watch your next video move. The first two walk the dot across the grey surface; the third lifts the "
           "whole surface (red). Drag the picture to turn it.")
col_sliders, col_picture = st.columns([1, 2.2])
settings = []
with col_sliders:
    for _, row in df_channel_advice.iterrows():
        feature = row["feature"]
        kind = df_features.loc[feature, "kind"]
        now = float(typical[feature])
        short = row["label"].split(" (")[0].split(" / ")[0]
        label, start = short, now
        if feature == "log2_duration":
            label, short = "Video length (minutes)", "Length"
            start = round(2 ** now / 60, 1)
            low = round(min(max(3.0, 2 ** df_channel_range.loc[feature, "low"] / 60), start), 1)
            high = round(max(min(30.0, 2 ** df_channel_range.loc[feature, "high"] / 60), start), 1)
            shown = st.slider(label, low, high, start, 0.5)
        elif kind == "trait":
            label, low, high, start = short + " (0-4)", 0, 4, int(round(now))
            shown = st.slider(label, low, high, start)
        elif kind == "trait_binary":
            label, low, high, start = short + " (0 = no, 1 = yes)", 0, 1, int(now >= 0.5)
            shown = int(st.toggle(short, value=now >= 0.5))
        else:
            label = short + " (characters)"
            low, high = float(df_channel_range.loc[feature, "low"]), float(df_channel_range.loc[feature, "high"])
            start = min(max(now, low), high)
            shown = st.slider(label, low, high, start)
        grid = np.linspace(low, high, 40)
        slope = df_channel_coefficients.loc[feature, "slope_per_unit"]
        if feature == "log2_duration":
            grid_change, change = slope * np.log2(grid / start), slope * np.log2(shown / start)
        else:
            grid_change, change = slope * (grid - start), slope * (shown - start)
        settings.append({"label": label, "short": short, "start": start, "shown": shown, "grid": grid, "grid_change": grid_change, "change": change})
    total_log_change = sum(setting["change"] for setting in settings)
    total_pct = round(np.expm1(total_log_change) * 100)
    st.metric("Estimated views vs typical video", f"{total_pct:+d}%" if total_pct != 0 else "no change")
    for setting, color in zip(settings, LEG_COLORS):
        st.markdown(f"<span style='color:{color}'>&#9632; {setting['short']}: <b>{np.expm1(setting['change']) * 100:+.0f}%</b></span>",
                    unsafe_allow_html=True)
with col_picture:
    if len(settings) == 3:
        st.plotly_chart(landscape(settings), use_container_width=True, key="landscape")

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
