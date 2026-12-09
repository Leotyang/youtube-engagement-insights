import json, os
import os
SCR = os.path.dirname(os.path.abspath(__file__))
cells = ["".join(c["source"]) for c in json.load(open("11_creator_drivers.ipynb"))["cells"]]
exec(cells[1].replace('"2026-11-26"', '"2026-12-06"').replace('"../dashboard/model"', '"../data/model_exploration/model"').replace('ANALYSIS_DIR = "../data/analysis"', 'ANALYSIS_DIR = "../data/model_exploration/analysis"').replace("import matplotlib.pyplot as plt", ""))
for i in (3, 6, 7): exec(cells[i])
A = np.logspace(0, 6, 25)
saved = pd.read_csv("../dashboard/model/effects.csv")

def run(Xtr, ytr, gtr, Xte, gte, seen=True):
    """Predictions of each design for test rows (X, y already raw); centered on training-channel means when seen."""
    mx, my = Xtr.groupby(gtr).transform("mean"), ytr.groupby(gtr).transform("mean")
    Xc, yc = Xtr - mx, ytr - my
    sd = Xc.std().replace(0, 1)
    Xc = (Xc / sd).values; yc = yc.values
    means = Xtr.groupby(gtr).mean() if seen else Xte.groupby(gte).mean()
    Xt = ((Xte - means.loc[gte].values) / sd).values
    w = 1 / gtr.map(gtr.value_counts()).values; w = w / w.mean()
    out = {"shared": RidgeCV(alphas=A, fit_intercept=False).fit(Xc, yc)}
    preds = {"shared": out["shared"].predict(Xt)}
    eq = RidgeCV(alphas=A, fit_intercept=False).fit(Xc, yc, sample_weight=w)
    preds["shared, channels equal"] = eq.predict(Xt)
    if seen:
        sep, mix = np.zeros(len(Xt)), preds["shared"].copy()
        resid = yc - out["shared"].predict(Xc)
        for ch in gte.unique():
            tr, te = (gtr == ch).values, (gte == ch).values
            if tr.sum() >= 10:
                sep[te] = RidgeCV(alphas=A, fit_intercept=False).fit(Xc[tr], yc[tr]).predict(Xt[te])
                mix[te] += RidgeCV(alphas=A, fit_intercept=False).fit(Xc[tr], resid[tr]).predict(Xt[te])
        preds["separate per channel"], preds["shared + channel adjustment"] = sep, mix
    return preds

def score(y, g, preds, n_by_channel, title):
    """Centered within channel on the test rows: how well does each design rank a channel's own videos?"""
    d = pd.DataFrame({"y": y.values, "g": g.values, **preds}); d = d[d.groupby("g")["y"].transform("size") >= 5]
    c = d.drop(columns="g") - d.groupby("g").transform("mean")
    size = d["g"].map(n_by_channel)
    print(f"\n{title}: {len(d)} test videos, {d.g.nunique()} channels")
    rows = []
    for m in preds:
        r2 = lambda k: 1 - ((c.y - c[m])[k] ** 2).sum() / (c.y[k] ** 2).sum()
        per = pd.Series({ch: 1 - ((c.y - c[m])[d.g == ch] ** 2).sum() / (c.y[d.g == ch] ** 2).sum() for ch in d.g.unique()})
        rows.append({"design": m, "R2 all videos": r2(size > 0), "R2 channels <50": r2(size < 50), "R2 50-200": r2((size >= 50) & (size <= 200)), "R2 >200": r2(size > 200),
                     "median channel R2": per.median(), "channels beating 'your average'": (per > 0).mean()})
    print(pd.DataFrame(rows).round(3).to_string(index=False))

for fmt in ["Shorts", "Long-form"]:
    cols = saved[(saved["format"] == fmt) & (saved["target"] == "views")]["feature"].tolist()
    mask = (df_videos["format"] == fmt) & (df_videos["age_days"] >= MIN_AGE_DAYS)
    X = pd.concat([log_age.rename("log_age"), df_features[cols]], axis=1)[mask].astype(float).reset_index(drop=True)
    y = df_targets.loc[mask, "views"].reset_index(drop=True); g = df_videos.loc[mask, "channel_id"].reset_index(drop=True)
    when = df_videos.loc[mask, "published_at"].reset_index(drop=True)
    n = g.value_counts()
    print(f"\n######## {fmt}: {len(X)} videos; channels <50: {(n<50).sum()}, 50-200: {((n>=50)&(n<=200)).sum()}, >200: {(n>200).sum()}")
    late = when.groupby(g).rank(pct=True) > 0.8
    keep = g.map((~late).groupby(g).sum()) >= 5
    tr, te = ~late & keep, late & keep
    score(y[te], g[te], run(X[tr], y[tr], g[tr], X[te], g[te]), n, "A. Train on each channel's older 80%, test on its newest 20%")
    preds = {}
    rng = np.random.default_rng(SEED); chans = rng.permutation(g.unique()); fold = g.map({ch: i % 10 for i, ch in enumerate(chans)})
    for f in range(10):
        p = run(X[fold != f], y[fold != f], g[fold != f], X[fold == f], g[fold == f], seen=False)
        for m in p: preds.setdefault(m, np.zeros(len(y)))[(fold == f).values] = p[m]
    score(y, g, preds, n, "B. Channels the model has never seen")
