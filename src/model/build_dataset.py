"""The modeling table: one row per tagged long-form video, with its features and log(day-7 views)
(docs/MODELING_ASSUMPTIONS.md sections 3-4). Writes BigQuery youtube.mart_long_form_videos (whole table replaced on
every run, so reruns are safe) and data/model/long_form_videos.csv.

    python src/model/build_dataset.py --curve general       # fill estimated day-7 views with the general curve
    python src/model/build_dataset.py --curve none          # recorded day 7 only; estimated rows left empty

Day 7 is "recorded" when a video has snapshots on both sides of age 7 at most MAX_BRACKET_DAYS apart (log views
interpolated in log age), otherwise "estimated": projected back from its earliest snapshot after day 7 with a growth
curve (growth_curve.py; general vs per-channel is decided in notebook 15)."""
import argparse
import os
import sys
import warnings

import numpy as np
import pandas as pd
from dotenv import load_dotenv
from google.cloud import bigquery

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "src", "model"))
import config
import growth_curve
from traits import get_traits

warnings.filterwarnings("ignore", message="BigQuery Storage module not found")
warnings.filterwarnings("ignore", message="Loading pandas DataFrame into BigQuery")

FREEZE_DATE = "2026-12-09"
FIRST_SNAPSHOT = "2026-10-15"
MIN_SECONDS = 180
MAX_SECONDS = 1800
TARGET_AGE = 7
MIN_AGE_DAYS = 7
MIN_CHANNEL_VIDEOS = 25
MAX_BRACKET_DAYS = 3
RARE_TRAITS = ["prank", "asmr_ambient", "haul_shopping"]
DATA_DIR = os.path.join(REPO, "data", "model")
MART_TABLE = "youtube.mart_long_form_videos"
MART_CSV = os.path.join(DATA_DIR, "long_form_videos.csv")
TRIAGE_PATH = os.path.join(REPO, "analysis", "human_vs_ai", "human_vs_llm_by_trait.csv")
CATEGORY_NAMES = {"1": "Film & Animation", "2": "Autos & Vehicles", "10": "Music", "15": "Pets & Animals", "17": "Sports",
                  "19": "Travel & Events", "20": "Gaming", "22": "People & Blogs", "23": "Comedy", "24": "Entertainment",
                  "25": "News & Politics", "26": "Howto & Style", "27": "Education", "28": "Science & Technology",
                  "29": "Nonprofits & Activism"}
META_FEATURES = {
    "log2_duration": ("Video length (doubled)", "Length and text", "numeric", 1),
    "title_length": ("Title length (+10 characters)", "Length and text", "numeric", 10),
    "description_length": ("Description length (+100 characters)", "Length and text", "numeric", 100),
    "n_tags": ("YouTube tags (+5)", "Length and text", "numeric", 5),
    "has_caption": ("Has uploaded captions", "Flags", "flag", 1),
    "is_hd": ("HD", "Flags", "flag", 1),
    "licensed_content": ("Licensed content", "Flags", "flag", 1),
    "made_for_kids": ("Made for kids", "Flags", "flag", 1),
    "paid_placement": ("Declares paid placement", "Flags", "flag", 1),
    "upload_night": ("Upload at night (0-6 PT)", "Upload time", "upload", 1),
    "upload_morning": ("Upload in the morning (6-12 PT)", "Upload time", "upload", 1),
    "upload_evening": ("Upload in the evening (18-24 PT)", "Upload time", "upload", 1),
    "upload_years": ("Upload date (years)", "Time control", "time", 1),
}
WEEKDAYS = ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# How a creator could act on each feature (for display only; the advice set is "candidate"). Abstract = changeable in
# principle but a judgment rather than something you can point to in the video. Fixed = the niche, the calendar trend,
# and legal or contract labels (paid placement must be declared when a video is sponsored, so never advise on it).
ABSTRACT_FEATURES = ["relatability", "wholesome_feel_good", "inspirational_motivational", "high_energy", "calm_relaxing", "emotional",
                     "production", "visual_dependency", "curiosity_gap_hook", "community_callbacks", "advice_tips", "experiment"]
FIXED_FEATURES = ["upload_years", "made_for_kids", "licensed_content", "paid_placement"]


def bq_client():
    load_dotenv(os.path.join(REPO, ".env"))
    return bigquery.Client(project=config.GCP_PROJECT_ID, location=config.BQ_LOCATION)


def resolve_freeze_date(client, wanted=FREEZE_DATE):
    """The wanted freeze date, or the latest snapshot before it if that day's ingest hasn't landed yet."""
    latest = str(client.query(f"SELECT MAX(snapshot_date) AS d FROM youtube.video_daily_snapshots "
                              f"WHERE snapshot_date <= '{wanted}'").to_dataframe()["d"].iloc[0])
    return latest


def load_panel(client, freeze_date, use_cache=True):
    """Every long-form video's snapshots (all videos on the sheet's channels, tagged or not) up to the freeze date,
    with lv = log(1 + views). Cached per freeze date in data/model/."""
    path = os.path.join(DATA_DIR, f"panel_long_form_{freeze_date}.parquet")
    if use_cache and os.path.exists(path):
        return pd.read_parquet(path)
    df_panel = client.query(f"""
    SELECT s.video_id, s.channel_id, s.snapshot_date, s.age_days, s.view_count
    FROM youtube.video_daily_snapshots s
    JOIN youtube.videos v ON v.id = s.video_id
    WHERE s.snapshot_date BETWEEN '{FIRST_SNAPSHOT}' AND '{freeze_date}' AND s.is_available
      AND v.duration_seconds > {MIN_SECONDS} AND v.duration_seconds <= {MAX_SECONDS}
    """).to_dataframe().sort_values(["video_id", "age_days"]).reset_index(drop=True)
    df_panel["snapshot_date"] = pd.to_datetime(df_panel["snapshot_date"])
    df_panel["lv"] = np.log1p(df_panel["view_count"].astype(float))
    os.makedirs(DATA_DIR, exist_ok=True)
    df_panel.to_parquet(path, index=False)
    return df_panel


def trait_table():
    """The 79 traits with their sheet label, category, scale and tag-check group (triage)."""
    df_traits = pd.DataFrame(get_traits()).rename(columns={"column": "feature", "name": "label", "category": "group"})
    df_triage = pd.read_csv(TRIAGE_PATH).rename(columns={"trait": "feature"})[["feature", "triage"]]
    return df_traits.merge(df_triage, on="feature", how="left").fillna({"triage": "not checked"})


def load_videos(client, freeze_date, trait_columns):
    """Tagged long-form videos (first tagging, tagged by the freeze date) that are available on the freeze date."""
    df_videos = client.query(f"""
    WITH tagged AS (SELECT * EXCEPT(tag_rank) FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY id ORDER BY tagged_at) AS tag_rank
                                                    FROM youtube.llm_tagged WHERE DATE(tagged_at) <= '{freeze_date}') WHERE tag_rank = 1)
    SELECT t.id AS video_id, v.snippet_channelId AS channel_id, c.snippet_title AS channel_title, v.snippet_title AS title,
           v.snippet_publishedAt AS published_at, v.duration_seconds, v.snippet_description AS description,
           v.snippet_tags AS tags, v.snippet_categoryId AS category_id, v.contentDetails_caption AS caption,
           v.contentDetails_definition AS definition, v.contentDetails_licensedContent AS licensed_content,
           v.status_madeForKids AS made_for_kids, v.paidProductPlacementDetails_hasPaidProductPlacement AS paid_placement,
           s.age_days AS age_days_at_freeze, s.view_count AS views_at_freeze,
           {", ".join("t." + column for column in trait_columns)}
    FROM tagged t
    JOIN youtube.videos v ON v.id = t.id
    JOIN youtube.channels c ON c.id = v.snippet_channelId
    JOIN youtube.video_daily_snapshots s ON s.video_id = t.id AND s.snapshot_date = '{freeze_date}'
    WHERE s.is_available AND v.duration_seconds > {MIN_SECONDS} AND v.duration_seconds <= {MAX_SECONDS}
    ORDER BY t.id""").to_dataframe()
    return df_videos.dropna(subset=trait_columns).reset_index(drop=True)


def value_at_age(df_panel, target_age):
    """Per video: recorded log views at exactly target_age (snapshots on both sides at most MAX_BRACKET_DAYS apart,
    interpolated in log age), and the earliest snapshot at or after target_age (the one an estimate starts from)."""
    df_before = df_panel[df_panel["age_days"] < target_age].groupby("video_id")[["age_days", "lv"]].last()
    df_after = df_panel[df_panel["age_days"] >= target_age].groupby("video_id")[["age_days", "lv"]].first()
    df_out = df_after.rename(columns={"age_days": "snapshot_age_days", "lv": "log_views_at_snapshot"}).join(
        df_before.rename(columns={"age_days": "age_before", "lv": "lv_before"}), how="left")
    df_out["bracket_gap_days"] = df_out["snapshot_age_days"] - df_out["age_before"]
    log_before = np.log(df_out["age_before"].clip(lower=0.01))
    log_after = np.log(df_out["snapshot_age_days"])
    weight = ((np.log(target_age) - log_before) / (log_after - log_before)).fillna(1.0)
    interpolated = df_out["lv_before"] + weight * (df_out["log_views_at_snapshot"] - df_out["lv_before"])
    recorded = df_out["bracket_gap_days"] <= MAX_BRACKET_DAYS
    df_out["log_views_recorded"] = np.where(recorded, interpolated, np.nan)
    return df_out[["snapshot_age_days", "log_views_at_snapshot", "bracket_gap_days", "log_views_recorded"]].reset_index()


def make_features(df_videos, trait_columns):
    """Section 4 features. Traits are 0-4 (or 0/1) numbers; upload time in Pacific time (afternoon and Monday are the
    baselines, as in notebook 11); one 0/1 column per YouTube category."""
    published_local = df_videos["published_at"].dt.tz_convert("America/Los_Angeles")
    hour = published_local.dt.hour
    df_features = pd.DataFrame({
        "log2_duration": np.log2(df_videos["duration_seconds"].astype(float)),
        "title_length": df_videos["title"].fillna("").str.len(),
        "description_length": df_videos["description"].fillna("").str.len(),
        "n_tags": df_videos["tags"].fillna("").apply(lambda tags: len([tag for tag in tags.split("|") if tag])),
        "has_caption": (df_videos["caption"] == "true").astype(int),
        "is_hd": (df_videos["definition"] == "hd").astype(int),
        "licensed_content": df_videos["licensed_content"].fillna(False).astype(int),
        "made_for_kids": df_videos["made_for_kids"].fillna(False).astype(int),
        "paid_placement": df_videos["paid_placement"].fillna(False).astype(int),
        "upload_night": (hour < 6).astype(int),
        "upload_morning": ((hour >= 6) & (hour < 12)).astype(int),
        "upload_evening": (hour >= 18).astype(int),
    })
    df_weekday = pd.DataFrame({f"day_{weekday}": (published_local.dt.day_name() == weekday).astype(int) for weekday in WEEKDAYS})
    df_category = pd.DataFrame({f"category_{category_id}": (df_videos["category_id"] == category_id).astype(int)
                                for category_id in sorted(df_videos["category_id"].dropna().unique(), key=int)})
    upload_years = (df_videos["published_at"] - pd.Timestamp("2026-01-01", tz="UTC")).dt.total_seconds() / (365.25 * 86400)
    return pd.concat([df_videos[trait_columns], df_features, df_weekday, df_category, upload_years.rename("upload_years")],
                     axis=1).astype(float)


def feature_info(feature_columns):
    """One row per model feature: label, group, kind, the step used for ranking advice (decision 12), its tag-check
    group, and whether it can be suggested (section 8: not subject matter, not 'drop or redefine'; plus length and
    title length)."""
    df_traits = trait_table().set_index("feature")
    rows = []
    for feature in feature_columns:
        if feature in df_traits.index:
            trait = df_traits.loc[feature]
            rows.append({"feature": feature, "label": trait["label"], "group": trait["group"],
                         "kind": "trait_binary" if trait["scale"] == "binary" else "trait", "step": 1,
                         "triage": trait["triage"], "definition": trait["definition"]})
        elif feature in META_FEATURES:
            label, group, kind, step = META_FEATURES[feature]
            rows.append({"feature": feature, "label": label, "group": group, "kind": kind, "step": step,
                         "triage": "metadata", "definition": ""})
        elif feature.startswith("day_"):
            rows.append({"feature": feature, "label": f"Upload on {feature[4:]}", "group": "Upload time", "kind": "weekday",
                         "step": 1, "triage": "metadata", "definition": "vs Monday"})
        else:
            category_id = feature.split("_", 1)[1]
            rows.append({"feature": feature, "label": f"Category: {CATEGORY_NAMES.get(category_id, category_id)}",
                         "group": "YouTube category", "kind": "category", "step": 1, "triage": "metadata", "definition": ""})
    df_info = pd.DataFrame(rows).set_index("feature")
    is_trait = df_info["kind"].str.startswith("trait")
    df_info["candidate"] = ((is_trait & (df_info["group"] != "Subject Matter") & (df_info["triage"] != "drop or redefine"))
                            | df_info.index.isin(["log2_duration", "title_length"]))
    return add_actionability(df_info)


def add_actionability(df_info):
    """'actionable', 'abstract' or 'fixed' per feature, and rough_tag for actionable traits the AI tags unreliably."""
    is_fixed = df_info["group"].isin(["Subject Matter", "YouTube category"]) | df_info.index.isin(FIXED_FEATURES)
    df_info["actionability"] = np.where(is_fixed, "fixed", np.where(df_info.index.isin(ABSTRACT_FEATURES), "abstract", "actionable"))
    df_info["rough_tag"] = (df_info["actionability"] == "actionable") & (df_info["triage"] == "drop or redefine")
    return df_info


def fit_curve(df_panel, kind):
    """The growth curve used for estimates: 'general' or 'channel' (shrinkage chosen by CV), fitted on all pairs."""
    df_pairs = growth_curve.build_pairs(df_panel)
    if kind == "general":
        return growth_curve.GrowthCurve().fit(df_pairs)
    shrink, _ = growth_curve.choose_shrink(df_pairs)
    return growth_curve.GrowthCurve(shrink=shrink).fit(df_pairs)


def curve_test(df_panel, distances=(14, 21, 30, 45), seed=585):
    """Section 6 test. Videos with recorded day-7 views and a recorded value at a later day d: pretend only day d
    exists, move it back to day 7 with each curve, and compare with the recorded day 7. Curves are refit without the
    test videos (5 folds by video); the per-channel shrinkage is chosen once on all pairs. Returns one row per video
    and distance with the log error of each method (estimate - recorded) and the chosen shrinkage."""
    df_pairs = growth_curve.build_pairs(df_panel)
    shrink, _ = growth_curve.choose_shrink(df_pairs, seed)
    df_day7 = value_at_age(df_panel, TARGET_AGE).dropna(subset=["log_views_recorded"])[["video_id", "log_views_recorded"]]
    channel_of = df_panel.drop_duplicates("video_id").set_index("video_id")["channel_id"]
    tests = []
    for distance in distances:
        df_later = value_at_age(df_panel, distance).dropna(subset=["log_views_recorded"])[["video_id", "log_views_recorded"]]
        tests.append(df_day7.merge(df_later, on="video_id", suffixes=["_7", "_later"]).assign(distance=distance))
    df_test = pd.concat(tests, ignore_index=True)
    df_test["channel_id"] = df_test["video_id"].map(channel_of)
    video_ids = df_test["video_id"].unique()
    video_fold = dict(zip(video_ids, np.random.default_rng(seed).permutation(len(video_ids)) % growth_curve.N_FOLDS))
    test_fold = df_test["video_id"].map(video_fold).to_numpy()
    pair_fold = df_pairs["video_id"].map(video_fold).fillna(-1).to_numpy()
    df_test["general"] = np.nan
    df_test["channel"] = np.nan
    for fold in range(growth_curve.N_FOLDS):
        rows = test_fold == fold
        df_fold = df_test[rows]
        for name, curve in [["general", growth_curve.GrowthCurve()], ["channel", growth_curve.GrowthCurve(shrink=shrink)]]:
            curve.fit(df_pairs, pair_fold != fold)
            df_test.loc[rows, name] = curve.shift(df_fold["log_views_recorded_later"], df_fold["distance"],
                                                  np.full(len(df_fold), TARGET_AGE), df_fold["channel_id"])
    df_test["no_growth"] = df_test["log_views_recorded_later"]
    for method in ["general", "channel", "no_growth"]:
        df_test[f"{method}_error"] = df_test[method] - df_test["log_views_recorded_7"]
    return df_test, shrink


def summarize_curve_test(df_test):
    """Typical error exp(median |log error|) - 1 and bias exp(mean log error) - 1, in %, by distance."""
    rows = []
    for distance, df_group in df_test.groupby("distance"):
        row = {"distance_days": distance, "videos": len(df_group), "channels": df_group["channel_id"].nunique()}
        for method in ["general", "channel", "no_growth"]:
            row[f"{method}_error_pct"] = np.expm1(df_group[f"{method}_error"].abs().median()) * 100
            row[f"{method}_bias_pct"] = np.expm1(df_group[f"{method}_error"].mean()) * 100
        rows.append(row)
    return pd.DataFrame(rows)


def estimate_day7(df_mart, curve):
    """Fill log_views_day7: recorded where available, else the earliest snapshot after day 7 moved back to day 7."""
    estimated = df_mart["day7_source"] == "estimated"
    df_out = df_mart.copy()
    df_out["log_views_day7"] = df_out["log_views_recorded"]
    if curve is not None:
        df_out.loc[estimated, "log_views_day7"] = curve.shift(df_out.loc[estimated, "log_views_at_snapshot"],
                                                              df_out.loc[estimated, "snapshot_age_days"],
                                                              np.full(estimated.sum(), TARGET_AGE),
                                                              df_out.loc[estimated, "channel_id"])
    return df_out


def build(client, freeze_date, df_panel):
    """The mart table before day-7 estimates are filled (log_views_day7 = recorded only)."""
    df_trait_info = trait_table()
    trait_columns = [trait for trait in df_trait_info["feature"] if trait not in RARE_TRAITS]
    df_videos = load_videos(client, freeze_date, trait_columns)
    df_videos = df_videos[df_videos["age_days_at_freeze"] >= MIN_AGE_DAYS].reset_index(drop=True)
    df_videos = df_videos.merge(value_at_age(df_panel, TARGET_AGE), on="video_id", how="inner")
    channel_count = df_videos["channel_id"].value_counts()
    df_videos = df_videos[df_videos["channel_id"].map(channel_count) >= MIN_CHANNEL_VIDEOS].reset_index(drop=True)
    df_features = make_features(df_videos, trait_columns)
    df_mart = pd.concat([df_videos[["video_id", "channel_id", "channel_title", "title", "published_at"]].assign(freeze_date=freeze_date),
                         df_videos[["age_days_at_freeze", "views_at_freeze"]], df_features,
                         df_videos[["snapshot_age_days", "log_views_at_snapshot", "bracket_gap_days", "log_views_recorded"]]], axis=1)
    df_mart["day7_source"] = np.where(df_mart["log_views_recorded"].notna(), "recorded", "estimated")
    df_mart["log_views_day7"] = df_mart["log_views_recorded"]
    return df_mart.sort_values(["channel_id", "published_at"]).reset_index(drop=True)


def feature_columns(df_mart):
    """Model features in the order they appear in the mart table."""
    first, last = list(df_mart.columns).index("views_at_freeze") + 1, list(df_mart.columns).index("snapshot_age_days")
    return list(df_mart.columns[first:last])


def write(client, df_mart):
    os.makedirs(DATA_DIR, exist_ok=True)
    df_mart.to_csv(MART_CSV, index=False)
    job_config = bigquery.LoadJobConfig(write_disposition="WRITE_TRUNCATE")
    client.load_table_from_dataframe(df_mart, f"{config.GCP_PROJECT_ID}.{MART_TABLE}", job_config=job_config).result()


def report(df_mart):
    estimated = df_mart[df_mart["day7_source"] == "estimated"]
    print(f"{len(df_mart):,} videos, {df_mart['channel_id'].nunique()} channels "
          f"(videos per channel: median {df_mart['channel_id'].value_counts().median():.0f}, "
          f"min {df_mart['channel_id'].value_counts().min()}, max {df_mart['channel_id'].value_counts().max()})")
    print(f"day 7 recorded {(df_mart['day7_source'] == 'recorded').sum():,}, estimated {len(estimated):,}")
    print("estimated from a snapshot at age (days): " + ", ".join(
        f"p{int(share * 100)} {estimated['snapshot_age_days'].quantile(share):.0f}" for share in [0.1, 0.25, 0.5, 0.75, 0.9]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--freeze", default=FREEZE_DATE)
    parser.add_argument("--curve", choices=["none", "general", "channel"], default="general")
    args = parser.parse_args()
    bq = bq_client()
    freeze_date = resolve_freeze_date(bq, args.freeze)
    print(f"freeze date {freeze_date} (wanted {args.freeze})")
    df_panel = load_panel(bq, freeze_date)
    df_mart = build(bq, freeze_date, df_panel)
    curve = None if args.curve == "none" else fit_curve(df_panel, args.curve)
    df_mart = estimate_day7(df_mart, curve).assign(day7_curve=args.curve)
    report(df_mart)
    write(bq, df_mart)
    print(f"wrote {MART_TABLE} and {MART_CSV}")
