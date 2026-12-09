import os
SCR = os.path.dirname(os.path.abspath(__file__))
exec(open(f"{SCR}/sens.py").read().split('print("\\n=== 0.')[0])
P = [(.8, 1.)]; R = [(.5, .7), (.7, .85), (.85, 1.)]
lin = [c for c in trusted if c in trait_info and X[c].max() > 1]
step_real = step.astype(float).copy()
Xb = X[g.map(g.value_counts()) >= 25]; wsd = (Xb - Xb.groupby(g[Xb.index]).transform("mean")).std()
rules = {"realistic (2 pts)": step_real.copy(), "Leo (1 pt)": step_real.copy(), "equal spread": step_real.copy()}
rules["Leo (1 pt)"].loc[lin] = 1.0
rules["equal spread"].loc[trusted] = wsd[trusted]
for name, st in rules.items():
    step = st
    for splits, nm in [(P, "newest20"), (R, "rolling ")]:
        d, s = test(splits, trusted, "separate"); c = gap(d)
        kinds = s.feature.map(lambda f: "length" if f == "log2_duration" else "title" if f == "title_length" else "trait")
        cuts = " ".join(f"{cut:.1%}->{s[s.lift.abs() >= cut].right.mean():.0%}/{(s.lift.abs() >= cut).sum()} (below {s[s.lift.abs() < cut].right.mean():.0%})" for cut in [.025, .05] if (s.lift.abs() < cut).any())
        print(f"{name:18s} {nm}: right {s.right.mean():.0%} of {len(s)} | gap avg {np.expm1(c.mean()):+.0%} median {np.expm1(c.median()):+.0%} | picks {kinds.value_counts().to_dict()} | cut: {cuts}")
step = step_real
print("length on channels: within-channel range of video length (min) for 23 channels, median of channel 10th/90th pct:")
dur = 2 ** X.loc[g.map(g.value_counts()) >= 25, "log2_duration"]
q = dur.groupby(g).quantile([.1, .9]).unstack()
print((q / 60).median().round(1).to_dict() if dur.max() > 100 else q.median().round(1).to_dict())
