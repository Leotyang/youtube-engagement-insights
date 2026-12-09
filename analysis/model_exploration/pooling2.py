import json, os
import os
SCR = os.path.dirname(os.path.abspath(__file__))
src = open(f"{SCR}/pooling.py").read().split("def run(")[0]
exec(src)
from sklearn.linear_model import Ridge
K = [np.inf, 30000, 10000, 3000, 1000, 300, 100, 30]   # per-channel adjustment penalty: inf = purely shared

def designs(Xtr, ytr, gtr, Xte, gte):
    """Shared slopes, plus per-channel deviations (or fully separate slopes) at one common penalty per design.
    Age is fitted but left out of the prediction (a creator can't change it)."""
    Xc = Xtr - Xtr.groupby(gtr).transform("mean"); yc = (ytr - ytr.groupby(gtr).transform("mean")).values
    sd = Xc.std().replace(0, 1); Xc = (Xc / sd).values
    Xt = ((Xte - Xtr.groupby(gtr).mean().loc[gte].values) / sd).values; Xt[:, 0] = 0
    shared = RidgeCV(alphas=A, fit_intercept=False).fit(Xc, yc); base = shared.predict(Xt); resid = yc - shared.predict(Xc)
    out = {("mix", np.inf): base}
    for k in K[1:]:
        mix, sep = base.copy(), np.zeros(len(Xt))
        for ch in gte.unique():
            tr, te = (gtr == ch).values, (gte == ch).values
            mix[te] += Ridge(alpha=k, fit_intercept=False).fit(Xc[tr], resid[tr]).predict(Xt[te])
            sep[te] = Ridge(alpha=k, fit_intercept=False).fit(Xc[tr], yc[tr]).predict(Xt[te])
        out[("mix", k)], out[("separate", k)] = mix, sep
    return out

def r2(y, g, p):
    ok = g.groupby(g).transform("size") >= 5
    yc = (y - y.groupby(g).transform("mean"))[ok]; p = pd.Series(p, index=y.index); pc = (p - p.groupby(g).transform("mean"))[ok]
    return 1 - ((yc - pc) ** 2).sum() / (yc ** 2).sum()

short = {"Shorts": ["curiosity_gap_hook", "listicle_ranking", "inspirational_motivational", "promotional", "commentary"],
         "Long-form": ["log2_duration", "reaction", "inspirational_motivational", "promotional", "has_caption"]}
for fmt in ["Shorts", "Long-form"]:
    allc = saved[(saved["format"] == fmt) & (saved["target"] == "views")]["feature"].tolist()
    mask = (df_videos["format"] == fmt) & (df_videos["age_days"] >= MIN_AGE_DAYS)
    y = df_targets.loc[mask, "views"].reset_index(drop=True); g = df_videos.loc[mask, "channel_id"].reset_index(drop=True)
    when = df_videos.loc[mask, "published_at"].reset_index(drop=True); pct = when.groupby(g).rank(pct=True)
    for name, cols in [("all features", allc), ("5 that held up", short[fmt])]:
        X = pd.concat([log_age.rename("log_age"), df_features[cols]], axis=1)[mask].astype(float).reset_index(drop=True)
        big = g.map(g.value_counts()) >= 25
        # tune on 60 -> 60-80% of each channel's timeline, report on the newest 20%
        tr, va = (pct <= .6) & big, (pct > .6) & (pct <= .8) & big
        v = {k: r2(y[va], g[va], p) for k, p in designs(X[tr], y[tr], g[tr], X[va], g[va]).items()}
        tr, te = (pct <= .8) & big, (pct > .8) & big
        preds = designs(X[tr], y[tr], g[tr], X[te], g[te]); t = {k: r2(y[te], g[te], p) for k, p in preds.items()}
        bm = max([k for k in v if k[0] == "mix"], key=v.get); bs = max([k for k in v if k[0] == "separate"], key=v.get)
        # random split for comparison (mixes old and new videos)
        rng = np.random.default_rng(SEED); rnd = pd.Series(rng.random(len(y))); a, b = (rnd < .8) & big, (rnd >= .8) & big
        rr = {k: r2(y[b], g[b], p) for k, p in designs(X[a], y[a], g[a], X[b], g[b]).items()}
        print(f"\n{fmt} | {name} | {te.sum()} newest test videos, {g[te].nunique()} channels")
        print(f"  newest 20%:  shared {t[('mix', np.inf)]:.3f} | mix (penalty {bm[1]:g}) {t[bm]:.3f} | separate (penalty {bs[1]:g}) {t[bs]:.3f} | best possible mix {max(t[k] for k in t if k[0]=='mix'):.3f}, separate {max(t[k] for k in t if k[0]=='separate'):.3f}")
        print(f"  random 20%:  shared {rr[('mix', np.inf)]:.3f} | mix {rr[bm]:.3f} | separate {rr[bs]:.3f} | best possible mix {max(rr[k] for k in rr if k[0]=='mix'):.3f}, separate {max(rr[k] for k in rr if k[0]=='separate'):.3f}")
