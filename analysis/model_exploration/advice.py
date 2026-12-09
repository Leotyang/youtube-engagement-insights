import os
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(f"{SCR}/pooling2.py").read().split("K = [np.inf")[0])
cols = saved[(saved["format"] == "Long-form") & (saved["target"] == "views")]["feature"].tolist()
mask = (df_videos["format"] == "Long-form") & (df_videos["age_days"] >= MIN_AGE_DAYS)
y = df_targets.loc[mask, "views"].reset_index(drop=True); g = df_videos.loc[mask, "channel_title"].reset_index(drop=True)
X = pd.concat([log_age.rename("log_age"), df_features[cols]], axis=1)[mask].astype(float).reset_index(drop=True)
pct = df_videos.loc[mask, "published_at"].reset_index(drop=True).groupby(g).rank(pct=True, method="first")
big = g.map(g.value_counts()) >= 25
subject = [c for c in cols if df_feature_info.loc[c, "group"] == "Subject Matter"]
levers = [c for c in cols if (c in trait_info and c not in subject) or c in ["log2_duration", "title_length"]]
trusted = [c for c in levers if df_feature_info.loc[c, "triage"] != "drop or redefine"]
step = df_feature_info["step"]; TOP = 3; PENALTY = 300
print(f"{big.sum()} videos, {g[big].nunique()} channels, {len(levers)} things a creator can change ({len(trusted)} with usable tags)")

def test(splits, pool, method, seed=0):
    """Per channel and split: pick TOP changes on the older videos, score them on the newer ones."""
    rng = np.random.default_rng(seed); parts, sugg = [], []
    for lo, hi in splits:
        tr, te = (pct <= lo) & big, (pct > lo) & (pct <= hi) & big
        Xc = X[tr] - X[tr].groupby(g[tr]).transform("mean"); yc = y[tr] - y[tr].groupby(g[tr]).transform("mean"); sd = Xc.std().replace(0, 1); Z = Xc / sd
        sh = RidgeCV(alphas=A, fit_intercept=False).fit(Z, yc).coef_ if method == "shared" else None
        for ch in g[te].unique():
            a, b = tr & (g == ch), te & (g == ch)
            if a.sum() < 12 or b.sum() < 5: continue
            raw = X.loc[a, pool]; ok = [c for c in pool if min((raw[c] > raw[c].median()).sum(), (raw[c] <= raw[c].median()).sum()) >= 5 or min((raw[c] < raw[c].median()).sum(), (raw[c] >= raw[c].median()).sum()) >= 5]
            if len(ok) < TOP: continue
            coef = sh if method == "shared" else Ridge(alpha=PENALTY, fit_intercept=False).fit(Z[a[tr].values], yc[a[tr].values]).coef_
            lift = pd.Series(coef, index=X.columns)[ok] / sd[ok] * step[ok]
            top = (pd.Series(rng.choice([-1., 1.], len(ok)), index=ok).sample(TOP, random_state=int(rng.integers(1e9))) if method == "random" else lift.reindex(lift.abs().sort_values(ascending=False).index).head(TOP))
            new = X.loc[b, top.index]; yn = y[b] - y[b].mean()
            follow = ((new - new.mean()) / raw[top.index].std() * np.sign(top)).sum(axis=1)
            parts.append(pd.DataFrame({"ch": ch, "split": lo, "follow": follow, "y": yn}))
            for c in top.index:
                if new[c].std() > 0: sugg.append({"ch": ch, "feature": c, "lift": np.exp(top[c]) - 1, "right": np.sign(np.corrcoef(new[c], yn)[0, 1]) == np.sign(top[c])})
    return pd.concat(parts), pd.DataFrame(sugg)

def gap(d):
    """Per channel: log-view gap between new videos that follow the advice more vs less (split at the median)."""
    r = {}
    for ch, e in d.groupby("ch"):
        gs = []
        for _, s in e.groupby("split"):
            hi = s.follow > s.follow.median()
            if hi.any() and (~hi).any(): gs.append(s.y[hi].mean() - s.y[~hi].mean())
        if gs: r[ch] = np.mean(gs)
    return pd.Series(r)

for title, splits in [("PRIMARY: older 80% -> newest 20%", [(.8, 1.)]), ("SECOND LOOK: rolling (50->70, 70->85, 85->100%)", [(.5, .7), (.7, .85), (.85, 1.)])]:
    print("\n" + title)
    for pool_name, pool in [("all changeable", levers), ("usable tags only", trusted)]:
        for method in ["separate", "shared"]:
            d, s = test(splits, pool, method); c = gap(d); rng = np.random.default_rng(1)
            boot = [c.sample(len(c), replace=True, random_state=int(rng.integers(1e9))).mean() for _ in range(2000)]
            null = []
            for _ in range(500):
                z = d.copy(); z["y"] = z.groupby(["ch", "split"])["y"].transform(lambda v: rng.permutation(v.values)); null.append(gap(z).mean())
            rate = s.groupby("ch").right.mean()
            print(f"  {pool_name:17s} {method:9s} {len(c)} channels, {len(d)} new videos | direction right {s.right.mean():.0%} of {len(s)} (channel avg {rate.mean():.0%}) | views gap follow-more vs less {np.expm1(c.mean()):+.0%} [90% {np.expm1(np.quantile(boot,.05)):+.0%},{np.expm1(np.quantile(boot,.95)):+.0%}] | channels gap>0 {(c>0).sum()}/{len(c)} | chance of this by luck {np.mean(np.array(null) >= c.mean()):.3f}")
        rr = [test(splits, pool, "random", seed=k) for k in range(20)]
        print(f"  {pool_name:17s} random 3  direction right {np.mean([q[1].right.mean() for q in rr]):.0%} | gap {np.expm1(np.mean([gap(q[0]).mean() for q in rr])):+.0%}")
d, s = test([(.8, 1.)], trusted, "separate"); c = gap(d)
s["label"] = df_feature_info.loc[s.feature, "label"].values
print("\nMost suggested:", s.groupby("label").agg(n=("ch", "size"), right=("right", "mean")).sort_values("n", ascending=False).head(10).round(2).to_dict("index"))
print(pd.concat([np.expm1(c).rename("gap"), s.groupby("ch").apply(lambda e: "; ".join(f"{'+' if l>0 else '-'}{n} ({l:+.0%}{'' if r else ', WRONG'})" for n, l, r in zip(e.label, e.lift, e.right)))], axis=1).sort_values("gap", ascending=False).round(2).to_string())
