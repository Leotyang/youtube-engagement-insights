import os
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(f"{SCR}/sens.py").read().split('print("\\n=== 0.')[0])
big = g.map(g.value_counts()) >= 25
pct_time = pct.copy()
# 1. prediction score: newest 20% vs a random 20% (penalty 300, separate per channel)
tr, te = (pct_time <= .8) & big, (pct_time > .8) & big
t = designs(X[tr], y[tr], g[tr], X[te], g[te]); print(f"share explained, newest 20%: {r2(y[te], g[te], t[('separate', 300)]):.3f}")
vals = []
for seed in range(5):
    rp = pd.Series(np.random.default_rng(seed).random(len(y))).groupby(g).rank(pct=True, method="first")
    tr, te = (rp <= .8) & big, (rp > .8) & big
    t = designs(X[tr], y[tr], g[tr], X[te], g[te]); vals.append(r2(y[te], g[te], t[('separate', 300)]))
print(f"share explained, random 20% (5 draws): {np.mean(vals):.3f} (range {min(vals):.3f} to {max(vals):.3f})")
# 2. advice direction: time vs random split
lin = [c for c in trusted if c in trait_info and X[c].max() > 1]; step = step.astype(float); step.loc[lin] = 1.0
d, s = test([(.8, 1.)], trusted, "separate"); print(f"advice right, newest 20%: {s.right.mean():.0%} of {len(s)}")
rr = []
for seed in range(5):
    pct = pd.Series(np.random.default_rng(seed).random(len(y))).groupby(g).rank(pct=True, method="first")
    d, s = test([(.8, 1.)], trusted, "separate"); rr.append(s.right.mean())
pct = pct_time
print(f"advice right, random 20% (5 draws): {np.mean(rr):.0%} (range {min(rr):.0%} to {max(rr):.0%})")
# 3. do neighbouring videos share luck? residual correlation between consecutive uploads
Xc = X[big] - X[big].groupby(g[big]).transform("mean"); yc = y[big] - y[big].groupby(g[big]).transform("mean"); sd = Xc.std().replace(0, 1); Z = Xc / sd
cors, cors_far = [], []
for ch in g[big].unique():
    m = (g[big] == ch).values
    res = pd.Series(yc[m].values - Ridge(alpha=300, fit_intercept=False).fit(Z[m], yc[m]).predict(Z[m]), index=pct[big][m].values).sort_index()
    cors.append(np.corrcoef(res.values[:-1], res.values[1:])[0, 1])
    sh = np.random.default_rng(0).permutation(res.values); cors_far.append(np.corrcoef(sh[:-1], sh[1:])[0, 1])
print(f"leftover luck, next upload vs previous: median channel correlation {np.median(cors):.2f}, positive in {np.mean(np.array(cors) > 0):.0%} of {len(cors)} channels (shuffled order: {np.median(cors_far):.2f})")
# 4. does the starting level drift? mean leftover in newest 20% vs older 80%, from a fit on the older 80%
gaps = []
for ch in g[big].unique():
    a, b = big & (g == ch) & (pct <= .8), big & (g == ch) & (pct > .8)
    mu = y[a].mean(); gaps.append(y[b].mean() - mu)
gaps = np.array(gaps)
print(f"newest 20% vs older 80% average log views: median channel {np.expm1(np.median(gaps)):+.0%}, channels higher {np.mean(gaps > 0):.0%}, typical size (median |gap|) {np.expm1(np.median(np.abs(gaps))):.0%}")
