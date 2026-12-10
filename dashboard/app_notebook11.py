"""Creator dashboard: pick a channel, move a slider per feature, see the predicted change in views, likes and likes
per 1,000 views compared with that channel's typical video. Reads the model files notebook 11 exports to
dashboard/model/ (no BigQuery at runtime).

Superseded by dashboard/app.py (per-channel advice, 2026-12-10); kept for reference.

Run: streamlit run dashboard/app_notebook11.py
"""
import json
import os

import numpy as np
import pandas as pd
import streamlit as st

MODEL_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "model")
TARGETS = ["views", "likes", "likes per 1k views"]
MAX_TRAIT_MOVE = 2
SUGGESTIONS = 3
NICHE_GROUPS = ["Subject Matter"]
UNRELIABLE = "drop or redefine"
UPLOAD_BLOCKS = ["night (0-6)", "morning (6-12)", "afternoon (12-18)", "evening (18-24)"]
WEEKDAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]

st.set_page_config(page_title="Creator Trait Explorer", layout="wide")


@st.cache_data
def load_model():
    df_effects = pd.read_csv(os.path.join(MODEL_DIR, "effects.csv"))
    df_channels = pd.read_csv(os.path.join(MODEL_DIR, "channels.csv"))
    df_features = pd.read_csv(os.path.join(MODEL_DIR, "features.csv"), index_col="feature")
    df_bootstrap = pd.read_csv(os.path.join(MODEL_DIR, "bootstrap.csv.gz"))
    bootstrap = {}
    for (format_name, target), df_group in df_bootstrap.groupby(["format", "target"]):
        bootstrap[(format_name, target)] = df_group.pivot(index="draw", columns="feature", values="coef")
    info = json.load(open(os.path.join(MODEL_DIR, "model_info.json")))
    return df_effects, df_channels, df_features, bootstrap, info


df_effects, df_channels, df_feature_info, bootstrap, info = load_model()

st.title("What can I change to get more views?")
st.caption(f"Model fitted on {sum(info['videos'].values()):,} tagged videos at least {info['min_age_days']} days old "
           f"(snapshot {info['snapshot_date']}). Every estimate compares a video with its own channel's typical video. "
           "These are associations in past data, not guaranteed results.")

with st.sidebar:
    format_name = st.radio("Format", ["Long-form", "Shorts"], horizontal=True)
    df_format_channels = df_channels[df_channels["format"] == format_name].sort_values("channel_title")
    channel_title = st.selectbox("Creator", df_format_channels["channel_title"])
    channel = df_format_channels[df_format_channels["channel_title"] == channel_title].iloc[0]
    sort_target = st.radio("Rank and suggest by", TARGETS, index=0)
    show_all = st.checkbox("Show features without a clear effect", value=False)

df_model = df_effects[df_effects["format"] == format_name]
features = df_model[df_model["target"] == "views"]["feature"].tolist()
coef = {target: df_model[df_model["target"] == target].set_index("feature")["coef"] for target in TARGETS}
df_rank = df_model[df_model["target"] == sort_target].set_index("feature")


def typical_values():
    """The channel's typical video: median of each feature; the most common upload block and weekday."""
    values = {}
    for feature in features:
        kind = df_feature_info.loc[feature, "kind"]
        if feature == "log2_duration":
            values[feature] = float(np.log2(max(round(2 ** channel[feature] / 60, 1), 0.1) * 60))
        elif kind not in ["upload_block", "weekday"]:
            values[feature] = float(round(channel[feature]))
    block_shares = {block: channel.get(f"upload_{block}", np.nan) for block in UPLOAD_BLOCKS}
    block_shares["afternoon (12-18)"] = 1 - np.nansum([share for block, share in block_shares.items() if block != "afternoon (12-18)"])
    values["upload_block"] = max(block_shares, key=lambda block: np.nan_to_num(block_shares[block], nan=-1))
    day_shares = {day: channel.get(f"day_{day}", np.nan) for day in WEEKDAYS}
    day_shares["Monday"] = 1 - np.nansum([share for day, share in day_shares.items() if day != "Monday"])
    values["weekday"] = max(day_shares, key=lambda day: np.nan_to_num(day_shares[day], nan=-1))
    return values


def as_feature_vector(values):
    """Slider values -> model feature values (upload block and weekday become their dummy columns)."""
    vector = {}
    for feature in features:
        kind = df_feature_info.loc[feature, "kind"]
        if kind == "upload_block":
            vector[feature] = float(feature == f"upload_{values['upload_block']}")
        elif kind == "weekday":
            vector[feature] = float(feature == f"day_{values['weekday']}")
        else:
            vector[feature] = values[feature]
    return pd.Series(vector)


typical = typical_values()


def push_to_widgets(values):
    """Write values into the widgets' own session state. Streamlit restores a widget from its key on every rerun,
    so this (not a widget's default value) is what moves the sliders after Suggest or Reset."""
    st.session_state["values"] = dict(values)
    st.session_state["w_duration"] = float(round(2 ** values["log2_duration"] / 60, 1))
    st.session_state["w_block"] = values["upload_block"]
    st.session_state["w_day"] = values["weekday"]
    for feature in features:
        kind = df_feature_info.loc[feature, "kind"]
        if kind in ["trait", "trait_binary"] or feature in ["title_length", "n_tags"]:
            st.session_state[f"w_{feature}"] = int(round(values[feature]))
        elif feature in ["has_caption", "paid_placement"]:
            st.session_state[f"w_{feature}"] = bool(values[feature] >= 0.5)


state_key = f"{format_name}|{channel['channel_id']}"
if st.session_state.get("loaded_for") != state_key:
    push_to_widgets(typical)
    st.session_state["loaded_for"] = state_key
    st.session_state.pop("suggested", None)


def suggest():
    """Best single-feature moves from the typical video, ranked by predicted gain on the chosen metric; a move counts
    only if at least 95% of bootstrap refits agree it helps (the same bar as a 'clear effect'). Traits move at most MAX_TRAIT_MOVE levels; subject-matter
    traits (the creator's niche) and traits whose AI tags disagreed with human tags are never suggested."""
    draws = bootstrap[(format_name, sort_target)]
    base = as_feature_vector(typical)
    candidates = []
    for feature in features:
        kind = df_feature_info.loc[feature, "kind"]
        if kind in ["trait", "trait_binary"] and (df_feature_info.loc[feature, "group"] in NICHE_GROUPS
                                                  or df_feature_info.loc[feature, "triage"] == UNRELIABLE):
            continue
        if kind in ["trait", "trait_binary"]:
            top = int(df_feature_info.loc[feature, "slider_max"])
            start = int(round(typical[feature]))
            options = [level for level in range(max(0, start - MAX_TRAIT_MOVE), min(top, start + MAX_TRAIT_MOVE) + 1) if level != start]
            for level in options:
                candidates.append((feature, level))
        elif feature == "log2_duration":
            candidates += [(feature, typical[feature] + 1), (feature, typical[feature] - 1)]
        elif feature == "title_length":
            candidates += [(feature, typical[feature] + 10), (feature, max(5, typical[feature] - 10))]
        elif feature == "n_tags":
            candidates += [(feature, typical[feature] + 5), (feature, max(0, typical[feature] - 5))]
        elif kind == "numeric":
            candidates.append((feature, 1 - round(typical[feature])))
    for block in UPLOAD_BLOCKS:
        if block != typical["upload_block"]:
            candidates.append(("upload_block", block))
    for day in WEEKDAYS:
        if day != typical["weekday"]:
            candidates.append(("weekday", day))
    scored = []
    for feature, value in candidates:
        moved = dict(typical)
        moved[feature] = value
        diff = as_feature_vector(moved) - base
        gains = draws[diff.index].fillna(0).values @ diff.values
        if (gains > 0).mean() >= 0.95:
            scored.append((float(np.median(gains)), feature, value))
    chosen = {}
    for gain, feature, value in sorted(scored, reverse=True):
        if feature not in chosen:
            chosen[feature] = value
        if len(chosen) == SUGGESTIONS:
            break
    values = dict(typical)
    values.update(chosen)
    push_to_widgets(values)
    st.session_state["suggested"] = list(chosen)


values = st.session_state["values"]

col_buttons = st.columns([1, 1, 4])
col_buttons[0].button("Suggest 3 changes", on_click=suggest, type="primary")
col_buttons[1].button("Reset to my typical video", on_click=lambda: (push_to_widgets(typical), st.session_state.pop("suggested", None)))
if st.session_state.get("suggested") is not None and st.session_state.get("loaded_for") == state_key:
    readable = {"upload_block": f"upload in the {st.session_state['values']['upload_block']}",
                "weekday": f"upload on {st.session_state['values']['weekday']}"}
    names = [readable.get(feature) or df_feature_info.loc[feature, "label"] for feature in st.session_state["suggested"]]
    col_buttons[2].info("Suggested: " + ", ".join(names) if names else "No single change clearly helps this creator.")

cards_area = st.container()

st.divider()


def effect_text(feature):
    row = df_rank.loc[feature]
    flag = "clear effect" if row["driver"] else "unclear"
    return f"{row['lift']:+.0%} {sort_target} per step ({flag}; range {row['low']:+.0%} to {row['high']:+.0%})"


left, right = st.columns(2)
with left:
    st.subheader("Length, title and upload")
    max_minutes = 3.0 if format_name == "Shorts" else 30.0
    st.session_state["w_duration"] = float(np.clip(st.session_state["w_duration"], 0.1 if format_name == "Shorts" else 3.0, max_minutes))
    new_minutes = st.slider("Video length (minutes)", 0.1 if format_name == "Shorts" else 3.0, max_minutes, step=0.1,
                            key="w_duration", help=effect_text("log2_duration"))
    values["log2_duration"] = float(np.log2(max(new_minutes * 60, 1)))
    if "title_length" in features:
        values["title_length"] = st.slider("Title length (characters)", 5, 100, key="w_title_length", help=effect_text("title_length"))
    if "n_tags" in features:
        values["n_tags"] = st.slider("YouTube tags", 0, 40, key="w_n_tags", help=effect_text("n_tags"))
    for feature in ["has_caption", "paid_placement"]:
        if feature in features:
            values[feature] = float(st.checkbox(df_feature_info.loc[feature, "label"], key=f"w_{feature}", help=effect_text(feature)))
    values["upload_block"] = st.selectbox("Upload time (Pacific)", UPLOAD_BLOCKS, key="w_block")
    values["weekday"] = st.selectbox("Upload day", WEEKDAYS, key="w_day")

    contrib_area = st.container()

with right:
    st.subheader("Content traits (0 = absent ... 4 = the whole video is this)")
    st.caption("Subject-matter traits are your niche: you can explore them, but Suggest never changes them. "
               "⚠ marks traits where the AI's tags did not match human tags on hand-checked videos; treat those effects with care.")
    trait_features = [feature for feature in features if df_feature_info.loc[feature, "kind"] in ["trait", "trait_binary"]]
    if not show_all:
        trait_features = [feature for feature in trait_features if df_rank.loc[feature, "driver"]]
    groups = df_feature_info.loc[trait_features, "group"].unique() if trait_features else []
    for group in groups:
        group_features = sorted([feature for feature in trait_features if df_feature_info.loc[feature, "group"] == group],
                                key=lambda feature: -abs(df_rank.loc[feature, "lift"]))
        with st.expander(f"{group} ({len(group_features)})", expanded=True):
            for feature in group_features:
                top = int(df_feature_info.loc[feature, "slider_max"])
                label = f"{df_feature_info.loc[feature, 'label']}  ·  {df_rank.loc[feature, 'lift']:+.0%}"
                if df_feature_info.loc[feature, "triage"] == UNRELIABLE:
                    label += "  ·  ⚠ AI tag less reliable"
                help_text = f"{df_feature_info.loc[feature, 'definition']}\n\n{effect_text(feature)}. Your typical: {typical[feature]:.0f}"
                values[feature] = float(st.slider(label, 0, top, key=f"w_{feature}", help=help_text))
    if not trait_features:
        st.caption("No trait has a clear effect for this format; tick 'Show features without a clear effect'.")

st.session_state["values"] = values
diff = as_feature_vector(values) - as_feature_vector(typical)
typical_numbers = {"views": channel["typical_views"], "likes": channel["typical_likes"], "likes per 1k views": channel["typical_like_rate"]}
cards = cards_area.columns(3)
for card, target in zip(cards, TARGETS):
    draws = bootstrap[(format_name, target)]
    change = np.exp(float(coef[target].reindex(diff.index).fillna(0) @ diff)) - 1
    spread = np.exp(draws[diff.index].fillna(0).values @ diff.values) - 1
    low, high = np.percentile(spread, [5, 95])
    predicted = typical_numbers[target] * (1 + change)
    unit = "" if target != "likes per 1k views" else " per 1k views"
    card.metric(f"Predicted {target}", f"{predicted:,.0f}{unit}" if target != "likes per 1k views" else f"{predicted:.1f}{unit}",
                f"{change:+.0%} vs typical", delta_color="normal")
    typical_text = f"{typical_numbers[target]:.1f}" if target == "likes per 1k views" else f"{typical_numbers[target]:,.0f}"
    card.caption(f"Typical: {typical_text}. 90% range of the change: {low:+.0%} to {high:+.0%}")

contrib_area.subheader("Where the change comes from")
contributions = (coef[sort_target].reindex(diff.index).fillna(0) * diff)
contributions = contributions[contributions.abs() > 1e-9]
if len(contributions):
    group_names = {"upload_block": "Upload time", "weekday": "Upload day"}
    contributions = contributions.groupby(
        [group_names.get(df_feature_info.loc[feature, "kind"], df_feature_info.loc[feature, "label"]) for feature in contributions.index]).sum()
    df_contrib = pd.DataFrame({"change": (np.exp(contributions) - 1) * 100})
    contrib_area.bar_chart(df_contrib.sort_values("change"), horizontal=True, y_label="% change in " + sort_target)
else:
    contrib_area.caption("Move a slider or press Suggest to see what each change adds.")

