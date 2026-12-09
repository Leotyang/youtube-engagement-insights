import json, os
import os
SCR = os.path.dirname(os.path.abspath(__file__))
cells = ["".join(c["source"]) for c in json.load(open("11_creator_drivers.ipynb"))["cells"]]
setup = cells[1].replace('"2026-11-26"', '"2026-12-06"').replace('"../dashboard/model"', '"../data/model_exploration/model"').replace('ANALYSIS_DIR = "../data/analysis"', 'ANALYSIS_DIR = "../data/model_exploration/analysis"').replace("import matplotlib.pyplot as plt", "")
exec(setup)
exec(cells[3].replace("SELECT t.id,", "SELECT t.id, t.tagged_at,"))
for i in (6, 7, 9): exec(cells[i])
old_enough = df_videos["age_days"] >= MIN_AGE_DAYS
first = pd.to_datetime(df_videos["tagged_at"], utc=True) < pd.Timestamp("2026-11-27 15:00", tz="UTC")
saved = pd.read_csv("../dashboard/model/effects.csv")
print("effects cols", saved.columns.tolist())
for fmt in ["Shorts", "Long-form"]:
    mask = (df_videos["format"] == fmt) & old_enough
    share = df_videos[mask]["channel_id"].value_counts(normalize=True)
    print(f"\n== {fmt}: all {mask.sum()} | first batch {(mask & first).sum()} | new batch {(mask & ~first).sum()} | channels {len(share)} | top1 {share.iloc[0]:.0%} top5 {share.head(5).sum():.0%} | median/channel {df_videos[mask]['channel_id'].value_counts().median():.0f}")
    s = saved[(saved["format"] == fmt) & (saved["target"] == "views")].set_index("feature")
    cols = [c for c in s.index if c in df_features.columns]
    meta = [c for c in cols if c not in trait_info]; tr = [c for c in cols if c in trait_info]
    def X(rows, names):
        return pd.concat([pd.DataFrame({"log_age": log_age[rows].values}), df_features.loc[rows, names].reset_index(drop=True)], axis=1)
    new = mask & ~first
    g = df_videos.loc[new, "channel_id"].reset_index(drop=True); y = df_targets.loc[new, "views"].reset_index(drop=True)
    coef, alpha = fit_ridge(X(new, cols), y, g)
    boot = bootstrap_coefficients(X(new, cols), y, g, alpha)
    step = df_feature_info.loc[cols, "step"]
    d = pd.DataFrame({"label": s.loc[cols, "label"], "triage": df_feature_info.loc[cols, "triage"], "lift1": s.loc[cols, "lift"], "driver1": s.loc[cols, "driver"] if "driver" in s else (s.loc[cols,"low"]>0)|(s.loc[cols,"high"]<0),
        "lift2": np.exp(coef[cols]*step)-1, "low2": np.exp(boot[cols].quantile(.05)*step)-1, "high2": np.exp(boot[cols].quantile(.95)*step)-1})
    d["same"] = np.sign(d.lift1) == np.sign(d.lift2)
    d["held"] = d.driver1 & d.same & ((d.low2 > 0) | (d.high2 < 0))
    n = int(d.driver1.sum())
    print(f"features {len(cols)} | old drivers {n} (expected by chance at 90% range ~{0.1*len(cols):.0f}) | same sign in new batch {int((d.driver1&d.same).sum())} | same sign and range excludes 0: {int(d.held.sum())} | non-driver same-sign {d[~d.driver1].same.mean():.0%} | Spearman {d.lift1.corr(d.lift2, method='spearman'):.2f}")
    print((d[d.driver1].sort_values("lift1", ascending=False).assign(**{c: (d[c]*100).round(0) for c in ["lift1","lift2","low2","high2"]}))[["label","triage","lift1","lift2","low2","high2","held"]].to_string(index=False))
    g = df_videos.loc[mask, "channel_id"].reset_index(drop=True); y = df_targets.loc[mask, "views"].reset_index(drop=True)
    ridge = lambda: RidgeCV(alphas=ALPHAS)
    rng = np.random.default_rng(SEED)
    shuf = []
    for _ in range(5):
        t = df_features.loc[mask, tr].reset_index(drop=True).groupby(g).transform(lambda c: rng.permutation(c.values))
        shuf.append(cv_r2(pd.concat([X(mask, meta), t], axis=1), y, g, ridge))
    print(f"FULL DATA within-channel CV R2 views: age {cv_r2(X(mask, []), y, g, ridge):.3f} | +meta {cv_r2(X(mask, meta), y, g, ridge):.3f} | +traits {cv_r2(X(mask, cols), y, g, ridge):.3f} | shuffled {np.mean(shuf):.3f}")
