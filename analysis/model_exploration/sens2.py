import os
SCR = os.path.dirname(os.path.abspath(__file__))
src = open(f"{SCR}/sens.py").read().split('print("\\n=== 0.')[0]
exec(src)
P = [(.8, 1.)]; R = [(.5, .7), (.7, .85), (.85, 1.)]
print("=== A. Threshold on predicted size (top 3 shown only if >= cut), realistic steps")
for splits, nm in [(P, "newest20"), (R, "rolling")]:
    d, s = test(splits, trusted, "separate")
    for cut in [0, .03, .05, .08, .10]:
        k = s[s.lift.abs() >= cut]
        per = k.groupby(["ch"]).size()
        print(f"  {nm} cut {cut:.0%}: right {k.right.mean():.0%} of {len(k)} | dropped right {s[s.lift.abs() < cut].right.mean() if (s.lift.abs() < cut).any() else float('nan'):.0%} of {(s.lift.abs() < cut).sum()} | channels with 0 kept {s.ch.nunique() - per.size}")
print("=== B. Equal steps: 1 within-channel spread for every feature")
Xb = X[g.map(g.value_counts()) >= 25]; Xw = Xb - Xb.groupby(g[Xb.index]).transform("mean"); wsd = Xw.std()
step_real = step.copy()
step = step_real.copy(); step.loc[trusted] = wsd[trusted]
for splits, nm in [(P, "newest20"), (R, "rolling")]:
    d, s = test(splits, trusted, "separate"); c = gap(d)
    rnd = np.mean([test(splits, trusted, "random", seed=k)[1].right.mean() for k in range(10)])
    print(f"  {nm}: right {s.right.mean():.0%} of {len(s)} (random {rnd:.0%}) | gap avg {np.expm1(c.mean()):+.0%} median {np.expm1(c.median()):+.0%}")
    print("    most suggested:", s.feature.value_counts().head(6).to_dict())
step = step_real
d, s = test(P, trusted, "separate")
print("  realistic steps most suggested:", s.feature.value_counts().head(6).to_dict())
print("=== C. Feature counts")
print("  in model:", X.shape[1] - 1, "+ log_age; traits in model:", sum(c in trait_info for c in X.columns), "; trait_info total:", len(trait_info))
print("  dropped traits:", [c for c in trait_info if c not in X.columns])
print("  metadata:", [c for c in X.columns if c not in trait_info])
print("  levers non-trait:", [c for c in levers if c not in trait_info])
print("  triage counts among traits in model:", df_feature_info.loc[[c for c in X.columns if c in trait_info], "triage"].value_counts().to_dict())
print("  subject matter traits:", len(subject))
