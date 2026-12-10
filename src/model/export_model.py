"""Exports for the app (docs/MODELING_ASSUMPTIONS.md section 11, step 5): every channel's model refit on all of its
videos in youtube.mart_long_form_videos, with the curve, model and penalty chosen in notebooks/15_channel_advice.ipynb
(read from data/model/notebook15_summary.csv, so run the notebook first).

    python src/model/export_model.py

Writes to dashboard/model/ under new names (channel_*), so the notebook-11 files the current app.py reads stay as
they are."""
import json
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import build_dataset as bd
import channel_model as cm

OUT_DIR = os.path.join(bd.REPO, "dashboard", "model")
SUMMARY_PATH = os.path.join(bd.DATA_DIR, "notebook15_summary.csv")
RECENT_VIDEOS = 10

if __name__ == "__main__":
    summary = pd.read_csv(SUMMARY_PATH).iloc[0]
    spec = {"kind": summary["spec_kind"], "alpha": float(summary["spec_alpha"])}
    if spec["kind"] == "enet":
        spec["l1_ratio"] = float(summary["spec_l1_ratio"])
    spec["free_time"] = str(summary.get("spec_free_time", False)) == "True"
    client = bd.bq_client()
    df_mart = client.query(f"SELECT * FROM {bd.MART_TABLE}").to_dataframe().sort_values(["channel_id", "published_at"]).reset_index(drop=True)
    if df_mart["day7_curve"].iloc[0] != summary["curve"] or str(df_mart["freeze_date"].iloc[0]) != str(summary["freeze_date"]):
        sys.exit(f"Mart table ({df_mart['day7_curve'].iloc[0]} curve, freeze {df_mart['freeze_date'].iloc[0]}) doesn't match "
                 f"notebook 15 ({summary['curve']}, {summary['freeze_date']}): rebuild with build_dataset.py --curve {summary['curve']}.")
    features = bd.feature_columns(df_mart)
    df_info = bd.feature_info(features)
    df_coefficients, df_advice, df_typical = cm.refit_all(df_mart, features, df_info, spec)
    recent = {channel_id: df_channel.tail(RECENT_VIDEOS)[cm.TARGET].median() for channel_id, df_channel in df_mart.groupby("channel_id")}
    df_typical.insert(4, "recent_median_log_views_day7", df_typical["channel_id"].map(recent))
    os.makedirs(OUT_DIR, exist_ok=True)
    df_coefficients.to_csv(os.path.join(OUT_DIR, "channel_coefficients.csv"), index=False)
    df_advice.to_csv(os.path.join(OUT_DIR, "channel_advice.csv"), index=False)
    df_typical.to_csv(os.path.join(OUT_DIR, "channel_typical_video.csv"), index=False)
    df_info.reset_index().to_csv(os.path.join(OUT_DIR, "channel_features.csv"), index=False)
    candidates = df_info.index[df_info["candidate"]].tolist()
    range_rows = []
    for channel_id, df_channel in df_mart.groupby("channel_id"):
        for feature in candidates:
            range_rows.append({"channel_id": channel_id, "feature": feature, "low": df_channel[feature].quantile(0.05),
                               "high": df_channel[feature].quantile(0.95)})
    pd.DataFrame(range_rows).to_csv(os.path.join(OUT_DIR, "channel_feature_range.csv"), index=False)
    info = {"freeze_date": str(summary["freeze_date"]), "target": "log(1 + views at day 7)", "model": summary["model"],
            "spec": spec, "recent_videos": RECENT_VIDEOS, "day7_curve": summary["curve"], "videos": int(len(df_mart)), "channels": int(df_mart["channel_id"].nunique()),
            "features": len(features), "candidates": int(df_info["candidate"].sum()),
            "scaling": "features centered on the channel average and divided by the pooled within-channel spread before the penalty",
            "per_step": "log_change_per_step = slope_per_unit x step (+1 trait point, switch a yes/no trait, doubled length, +10 title characters)",
            "backtest": {key: (float(value) if not isinstance(value, str) else value) for key, value in summary.items()
                         if key.startswith(("newest 20%", "three periods"))}}
    with open(os.path.join(OUT_DIR, "channel_model_info.json"), "w") as file:
        json.dump(info, file, indent=2)
    print(f"{len(df_advice['channel_id'].unique())} channels, {len(df_coefficients):,} coefficient rows, "
          f"{len(df_advice)} suggestions -> {OUT_DIR}")
