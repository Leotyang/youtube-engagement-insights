"""Growth curves for moving a video's log views from one age to another (docs/MODELING_ASSUMPTIONS.md section 6).

General curve: one curve G(age) for every long-form video, fitted on every video's growth between consecutive daily
snapshots (notebook 08, option 1). Per-channel curve: the general curve times a channel factor k, shrunk toward 1
(notebook 07, option 2). Moving log views from age a to age b adds k x [G(b) - G(a)] (k = 1 for the general curve)."""
import numpy as np
import pandas as pd

KNOTS = np.array(list(range(1, 31)) + [35, 40, 45, 52, 60, 70, 80, 90, 105, 120, 140, 160, 180, 210, 240, 270, 300,
                                       340, 400, 450], dtype=float)
SHRINK_GRID = [0, 0.1, 1, 10, 100, 1000, 10000]
N_FOLDS = 5


def basis(ages):
    """Linear-interpolation weights of each age on KNOTS, without the day-1 column (G(1) = 0 by definition)."""
    ages = np.clip(np.asarray(ages, dtype=float), KNOTS[0], KNOTS[-1])
    upper = np.clip(np.searchsorted(KNOTS, ages, side="right"), 1, len(KNOTS) - 1)
    weight = (ages - KNOTS[upper - 1]) / (KNOTS[upper] - KNOTS[upper - 1])
    out = np.zeros((len(ages), len(KNOTS)))
    out[np.arange(len(ages)), upper - 1] = 1 - weight
    out[np.arange(len(ages)), upper] = weight
    return out[:, 1:]


def build_pairs(df_panel):
    """Consecutive snapshots of the same video (start age >= 1 day, start views > 0): the growth the curve is fitted to.
    Most pairs are 1 day apart; Oct 15 -> 21 and the missed runs (Nov 8, Dec 1) give longer ones."""
    df_values = df_panel[["video_id", "channel_id", "age_days", "lv"]].copy()
    df_values["lv_prev"] = df_values.groupby("video_id")["lv"].shift()
    df_values["age_prev"] = df_values.groupby("video_id")["age_days"].shift()
    df_pairs = df_values[(df_values["lv_prev"] > 0) & (df_values["age_prev"] >= 1)].reset_index(drop=True)
    df_pairs["growth"] = df_pairs["lv"] - df_pairs["lv_prev"]
    return df_pairs


class GrowthCurve:
    """Fit with fit(df_pairs, rows); shift(log_views, age_from, age_to, channel_ids) moves log views between ages.
    shrink = None gives the general curve; a number gives the per-channel curve with that shrinkage."""

    def __init__(self, shrink=None):
        self.shrink = shrink
        self.knots = None
        self.factors = {}

    def fit(self, df_pairs, rows=None):
        rows = np.ones(len(df_pairs), dtype=bool) if rows is None else np.asarray(rows)
        pair_basis = basis(df_pairs["age_days"].to_numpy()[rows]) - basis(df_pairs["age_prev"].to_numpy()[rows])
        growth = df_pairs["growth"].to_numpy()[rows]
        self.knots = np.linalg.lstsq(pair_basis, growth, rcond=None)[0]
        if self.shrink is not None:
            curve_growth = pair_basis @ self.knots
            df_k = pd.DataFrame({"channel": df_pairs["channel_id"].to_numpy()[rows], "xy": curve_growth * growth,
                                 "xx": curve_growth ** 2}).groupby("channel").sum()
            self.factors = ((df_k["xy"] + self.shrink) / (df_k["xx"] + self.shrink)).to_dict()
        return self

    def G(self, ages):
        return basis(ages) @ self.knots

    def factor(self, channel_ids):
        return np.array([self.factors.get(channel_id, 1.0) for channel_id in channel_ids])

    def shift(self, log_views, age_from, age_to, channel_ids):
        return np.asarray(log_views) + self.factor(channel_ids) * (self.G(age_to) - self.G(age_from))


def choose_shrink(df_pairs, seed=585):
    """Shrinkage for the channel factors, chosen like notebook 07: predict held-out videos' pair growth (5 folds by
    video); returns the best value and the CV table."""
    video_ids = df_pairs["video_id"].unique()
    video_fold = dict(zip(video_ids, np.random.default_rng(seed).permutation(len(video_ids)) % N_FOLDS))
    fold = df_pairs["video_id"].map(video_fold).to_numpy()
    pair_basis = basis(df_pairs["age_days"]) - basis(df_pairs["age_prev"])
    growth = df_pairs["growth"].to_numpy()
    squared_errors = {shrink: np.zeros(len(growth)) for shrink in SHRINK_GRID}
    for fold_number in range(N_FOLDS):
        train = fold != fold_number
        base = GrowthCurve(shrink=0).fit(df_pairs, train)
        curve_growth = pair_basis @ base.knots
        df_k = pd.DataFrame({"channel": df_pairs["channel_id"].to_numpy()[train], "xy": curve_growth[train] * growth[train],
                             "xx": curve_growth[train] ** 2}).groupby("channel").sum()
        test_channels = df_pairs["channel_id"].to_numpy()[~train]
        for shrink in SHRINK_GRID:
            factors = ((df_k["xy"] + shrink) / (df_k["xx"] + shrink)).reindex(test_channels).fillna(1.0).to_numpy()
            squared_errors[shrink][~train] = (factors * curve_growth[~train] - growth[~train]) ** 2
    df_cv = pd.DataFrame({"shrink": SHRINK_GRID, "mse": [squared_errors[shrink].mean() for shrink in SHRINK_GRID]})
    return df_cv.loc[df_cv["mse"].idxmin(), "shrink"], df_cv
