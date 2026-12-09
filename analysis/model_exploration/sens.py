import os
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(f"{SCR}/advice.py").read().split("def test(")[0])
p2 = open(f"{SCR}/pooling2.py").read()
exec("K = [np.inf" + p2.split("K = [np.inf")[1].split("short = {")[0])


def test(splits, pool, method, seed=0, top_n=3, min_side=5, penalty=300, min_videos=25):
    rng = np.random.default_rng(seed); parts, sugg = [], []
    bigm = g.map(g.value_counts()) >= min_videos
    for lo, hi in splits:
        tr, te = (pct <= lo) & bigm, (pct > lo) & (pct <= hi) & bigm
        Xc = X[tr] - X[tr].groupby(g[tr]).transform("mean"); yc = y[tr] - y[tr].groupby(g[tr]).transform("mean"); sd = Xc.std().replace(0, 1); Z = Xc / sd
        for ch in g[te].unique():
            a, b = tr & (g == ch), te & (g == ch)
            if a.sum() < 12 or b.sum() < 5: continue
            raw = X.loc[a, pool]
            ok = [c for c in pool if min((raw[c] > raw[c].median()).sum(), (raw[c] <= raw[c].median()).sum()) >= min_side or min((raw[c] < raw[c].median()).sum(), (raw[c] >= raw[c].median()).sum()) >= min_side]
            if len(ok) < top_n: continue
            coef = Ridge(alpha=penalty, fit_intercept=False).fit(Z[a[tr].values], yc[a[tr].values]).coef_
            lift = pd.Series(coef, index=X.columns)[ok] / sd[ok] * step[ok]
            if method == "random":
                top = pd.Series(rng.choice([-1., 1.], len(ok)), index=ok).sample(top_n, random_state=int(rng.integers(1e9)))
            else:
                top = lift.reindex(lift.abs().sort_values(ascending=False).index).head(top_n)
            new = X.loc[b, top.index]; yn = y[b] - y[b].mean()
            follow = ((new - new.mean()) / raw[top.index].std().replace(0, 1) * np.sign(top)).sum(axis=1)
            parts.append(pd.DataFrame({"ch": ch, "split": lo, "follow": follow, "y": yn}))
            for rank, c in enumerate(top.index):
                if new[c].std() > 0:
                    sugg.append({"ch": ch, "n_train": int(a.sum()), "rank": rank + 1, "feature": c, "lift": np.exp(top[c]) - 1,
                                 "right": np.sign(np.corrcoef(new[c], yn)[0, 1]) == np.sign(top[c])})
    return pd.concat(parts), pd.DataFrame(sugg)


def gap(d):
    r = {}
    for ch, e in d.groupby("ch"):
        gs = []
        for _, s in e.groupby("split"):
            hi = s.follow > s.follow.median()
            if hi.any() and (~hi).any(): gs.append(s.y[hi].mean() - s.y[~hi].mean())
        if gs: r[ch] = np.mean(gs)
    return pd.Series(r)


P = [(.8, 1.)]
R = [(.5, .7), (.7, .85), (.85, 1.)]


def line(label, **kw):
    out = []
    for splits in [P, R]:
        d, s = test(splits, trusted, "separate", **kw); c = gap(d)
        rnd = np.mean([test(splits, trusted, "random", seed=k, **kw)[1].right.mean() for k in range(10)])
        out.append(f"right {s.right.mean():.0%} of {len(s)} (random {rnd:.0%}) | gap avg {np.expm1(c.mean()):+.0%} median {np.expm1(c.median()):+.0%} | {len(c)} ch")
    print(f"{label:28s} newest20: {out[0]}  ||  rolling: {out[1]}")


print("\n=== 0. Base, all changeable vs usable tags")
for name, pool in [("all changeable (62)", levers), ("usable tags (41)", trusted)]:
    d, s = test(P, pool, "separate"); d2, s2 = test(R, pool, "separate")
    print(f"{name:22s} right {s.right.mean():.0%} of {len(s)} | rolling {s2.right.mean():.0%} of {len(s2)}")

print("\n=== 1. Penalty: share of within-channel view differences explained (separate models)")
big = g.map(g.value_counts()) >= 25
tr, va = (pct <= .6) & big, (pct > .6) & (pct <= .8) & big
v = designs(X[tr], y[tr], g[tr], X[va], g[va])
tr2, te2 = (pct <= .8) & big, (pct > .8) & big
t = designs(X[tr2], y[tr2], g[tr2], X[te2], g[te2])
for k in K[1:]:
    print(f"  penalty {k:>6g}: tuning (60->80%) {r2(y[va], g[va], v[('separate', k)]):+.3f} | newest 20% {r2(y[te2], g[te2], t[('separate', k)]):+.3f}")
for k in [30, 100, 300, 1000, 3000]:
    line(f"penalty {k}", penalty=k)

print("\n=== 2. Minimum videos per channel")
n = g.value_counts()
for m in [15, 25, 40, 60]:
    print(f"  >= {m}: {(n >= m).sum()} channels, {n[n >= m].sum()} videos")
    line(f"  min {m}", min_videos=m)

print("\n=== 3. How many suggestions")
d, s = test(P, trusted, "separate", top_n=5); d2, s2 = test(R, trusted, "separate", top_n=5)
print("  right by rank (newest 20%):", s.groupby("rank").right.agg(["mean", "size"]).round(2).to_dict("index"))
print("  right by rank (rolling):   ", s2.groupby("rank").right.agg(["mean", "size"]).round(2).to_dict("index"))
for k in [1, 3, 5]:
    line(f"top {k}", top_n=k)

print("\n=== 4. Must vary on the channel: videos on either side of the median")
for m in [1, 3, 5, 8]:
    line(f"min side {m}", min_side=m)

print("\n=== 5. Not-enough-evidence candidates (top 3, usable tags)")
for splits, nm in [(P, "newest20"), (R, "rolling")]:
    d, s = test(splits, trusted, "separate")
    s["size"] = pd.cut(s.lift.abs(), [0, .02, .05, .10, 10], labels=["<2%", "2-5%", "5-10%", ">10%"])
    s["ntr"] = pd.cut(s.n_train, [0, 30, 60, 10000], labels=["<30 train", "30-60", ">60"])
    print(f"  {nm} by suggested size:", s.groupby("size", observed=True).right.agg(["mean", "size"]).round(2).to_dict("index"))
    print(f"  {nm} by channel's training videos:", s.groupby("ntr", observed=True).right.agg(["mean", "size"]).round(2).to_dict("index"))

print("\n=== 6. Age cutoff: videos kept in the 23 channels' long-form set")
allv = (df_videos["format"] == "Long-form")
ages = df_videos.loc[allv, "age_days"]
for a in [7, 14, 30]:
    print(f"  age >= {a}: {(ages >= a).sum()} long-form videos (all channels)")

print("\n=== 7. Step sizes vs within-channel spread (big channels)")
Xb = X[big]; Xw = Xb - Xb.groupby(g[big]).transform("mean")
tr_cols = [c for c in trusted if c in trait_info]
print(f"  traits: median within-channel SD {Xw[tr_cols].std().median():.2f} points; 2 points = {2 / Xw[tr_cols].std().median():.1f} SD")
for c in ["log2_duration", "title_length"]:
    print(f"  {c}: within-channel SD {Xw[c].std():.2f}; step {step[c]} = {step[c] / Xw[c].std():.1f} SD")
bins = [c for c in tr_cols if X[c].max() <= 1]
print(f"  binary usable traits: {bins}")
