"""One regression per channel, its time-ordered backtest, and the top-3 advice (docs/MODELING_ASSUMPTIONS.md sections
5, 7 and 8).

Every channel's videos are ranked by upload date (percentile, ties by order). A split (lo, hi) learns from each
channel's videos at or below lo and checks on those in (lo, hi]. Features are centered on the channel's training
average and divided by their pooled within-channel spread (computed on the split's training rows of every channel),
so one penalty treats every feature alike; the outcome is centered too, so there is no intercept to penalize."""
import warnings

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import ElasticNet, Ridge

TARGET = "log_views_day7"
TIME_FEATURE = "upload_years"
TUNING_SPLITS = [(0.6, 0.8)]
FINAL_SPLITS = [(0.8, 1.0)]
PERIOD_SPLITS = [(0.5, 0.7), (0.7, 0.85), (0.85, 1.0)]
RIDGE_GRID = [30, 100, 300, 1000, 3000, 10000, 30000]
ENET_ALPHA_GRID = list(np.round(np.logspace(-2.5, 1.5, 17), 5))
ENET_L1_GRID = [0.1, 0.3, 0.5, 0.7, 0.9]
MIN_TRAIN = 12
MIN_TEST = 5
TOP_N = 3
MIN_SIDE = 5
N_RANDOM_DRAWS = 10
SEED = 585
FREE_TIME = False
SCALE_LIMITS = {"trait": [0, 4], "trait_binary": [0, 1]}


def timeline_rank(df_mart):
    """Each video's place in its channel's upload order, as a percentile (ties broken by order)."""
    return df_mart.sort_values("published_at").groupby("channel_id")["published_at"].rank(pct=True, method="first").reindex(df_mart.index)


def pooled_spread(df_X, channel_ids):
    """Standard deviation of (value - channel average), pooled over channels; 1 for a feature that never varies."""
    spread = (df_X - df_X.groupby(channel_ids).transform("mean")).std()
    return spread.where(spread > 1e-9, 1.0)


def make_model(spec):
    if spec["kind"] == "ridge":
        return Ridge(alpha=spec["alpha"], fit_intercept=False)
    return ElasticNet(alpha=spec["alpha"], l1_ratio=spec["l1_ratio"], fit_intercept=False, max_iter=20000)


def fit_channel(df_X, y, spread, spec):
    """Fit one channel. Returns per-unit slopes (log views per unit of each feature) and the training averages.
    With spec["free_time"], the time control (TIME_FEATURE) is left unpenalized: the other features and the outcome
    have the time trend taken out first (Frisch-Waugh), the penalized model is fit on what is left, and the time
    slope is then the plain least-squares slope of what the other features don't explain."""
    x_mean, y_mean = df_X.mean(), y.mean()
    Z = ((df_X - x_mean) / spread).to_numpy()
    y_centered = (y - y_mean).to_numpy()
    time_column = list(df_X.columns).index(TIME_FEATURE) if TIME_FEATURE in df_X.columns else None
    free_time = spec.get("free_time", False) and time_column is not None and (Z[:, time_column] ** 2).sum() > 1e-12
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", ConvergenceWarning)
        if not free_time:
            coef = make_model(spec).fit(Z, y_centered).coef_
        else:
            time = Z[:, time_column]
            others = np.delete(Z, time_column, axis=1)
            time_share = time @ time
            others_left = others - np.outer(time, time @ others / time_share)
            y_left = y_centered - time * (time @ y_centered / time_share)
            coef_others = make_model(spec).fit(others_left, y_left).coef_
            coef = np.insert(coef_others, time_column, time @ (y_centered - others @ coef_others) / time_share)
    return {"slope": pd.Series(coef, index=df_X.columns) / spread, "x_mean": x_mean, "y_mean": y_mean}


def predict(fit, df_X):
    return fit["y_mean"] + (df_X - fit["x_mean"]) @ fit["slope"]


def varying(df_X, candidates, min_side=MIN_SIDE):
    """Candidates that vary on the channel: at least min_side videos on either side of the channel's median."""
    keep = []
    for feature in candidates:
        values = df_X[feature]
        median = values.median()
        above_split = min((values > median).sum(), (values <= median).sum())
        below_split = min((values < median).sum(), (values >= median).sum())
        if max(above_split, below_split) >= min_side:
            keep.append(feature)
    return keep


def pick_advice(slope, df_X, df_info, top_n=TOP_N):
    """Top suggestions by size of the predicted change per step (decision 12), each 'more' (+) or 'less' (-).
    Features with a zero slope (elastic net) are never suggested, nor a step past the end of a trait's scale from the
    channel's typical (median) video, e.g. 'more' of a 0-4 trait the channel already scores 4 on. Returns log change
    per step, sorted by size."""
    options = varying(df_X, df_info.index[df_info["candidate"]].tolist())
    lift = (slope[options] * df_info.loc[options, "step"]).astype(float)
    lift = lift[lift != 0]
    typical = df_X[lift.index].median()
    for feature in lift.index:
        limits = SCALE_LIMITS.get(df_info.loc[feature, "kind"])
        if limits and ((lift[feature] > 0 and typical[feature] >= limits[1]) or (lift[feature] < 0 and typical[feature] <= limits[0])):
            lift = lift.drop(feature)
    return lift.reindex(lift.abs().sort_values(ascending=False).index).head(top_n), options


def score_suggestions(lift, df_new, y_new):
    """Right direction: the sign of the feature's correlation with log views among the new videos matches the advice
    (features constant among the new videos are not checked)."""
    rows = []
    for rank, feature in enumerate(lift.index):
        if df_new[feature].std() > 0:
            correlation = np.corrcoef(df_new[feature], y_new)[0, 1]
            rows.append({"rank": rank + 1, "feature": feature, "lift": lift[feature],
                         "right": np.sign(correlation) == np.sign(lift[feature])})
    return rows


def follow_score(lift, df_new, df_old):
    """How closely each new video follows the suggestions: sum of sign x (value - new average) / training spread."""
    spread = df_old[lift.index].std().replace(0, 1.0)
    return ((df_new[lift.index] - df_new[lift.index].mean()) / spread * np.sign(lift)).sum(axis=1)


def backtest(df_mart, features, df_info, spec, splits, target=TARGET, n_random=N_RANDOM_DRAWS, seed=SEED):
    """Run the per-channel backtest over splits. Returns predictions (one row per checked video), suggestions (one
    row per checked suggestion), follow scores (one row per checked video, for the views gap) and the same two for
    the random baseline (3 random candidates with a random sign, n_random draws)."""
    rng = np.random.default_rng(seed)
    rank = timeline_rank(df_mart)
    predictions, suggestions, follows, random_suggestions, random_follows = [], [], [], [], []
    for lo, hi in splits:
        train, test = rank <= lo, (rank > lo) & (rank <= hi)
        spread = pooled_spread(df_mart.loc[train, features], df_mart.loc[train, "channel_id"])
        for channel_id in df_mart["channel_id"].unique():
            old = train & (df_mart["channel_id"] == channel_id)
            new = test & (df_mart["channel_id"] == channel_id)
            if old.sum() < MIN_TRAIN or new.sum() < MIN_TEST:
                continue
            df_old, df_new = df_mart.loc[old, features], df_mart.loc[new, features]
            fit = fit_channel(df_old, df_mart.loc[old, target], spread, spec)
            y_new = df_mart.loc[new, target]
            predictions.append(pd.DataFrame({"video_id": df_mart.loc[new, "video_id"], "channel_id": channel_id, "split": lo,
                                             "actual": y_new, "predicted": predict(fit, df_new)}))
            y_centered = y_new - y_new.mean()
            lift, options = pick_advice(fit["slope"], df_old, df_info)
            if len(lift) > 0:
                suggestions += [{"channel_id": channel_id, "split": lo, "n_train": int(old.sum()), **row}
                                for row in score_suggestions(lift, df_new, y_centered)]
                follows.append(pd.DataFrame({"channel_id": channel_id, "split": lo, "follow": follow_score(lift, df_new, df_old),
                                             "y": y_centered}))
            if len(options) >= TOP_N:
                for draw in range(n_random):
                    picked = rng.choice(options, TOP_N, replace=False)
                    random_lift = pd.Series(rng.choice([-1.0, 1.0], TOP_N), index=picked)
                    random_suggestions += [{"channel_id": channel_id, "split": lo, "draw": draw, **row}
                                           for row in score_suggestions(random_lift, df_new, y_centered)]
                    random_follows.append(pd.DataFrame({"channel_id": channel_id, "split": lo, "draw": draw,
                                                        "follow": follow_score(random_lift, df_new, df_old), "y": y_centered}))
    suggestion_columns = ["channel_id", "split", "n_train", "rank", "feature", "lift", "right"]
    return {"predictions": pd.concat(predictions, ignore_index=True), "suggestions": pd.DataFrame(suggestions, columns=suggestion_columns),
            "follows": pd.concat([pd.DataFrame(columns=["channel_id", "split", "follow", "y"])] + follows, ignore_index=True),
            "random_suggestions": pd.DataFrame(random_suggestions, columns=suggestion_columns[:2] + ["draw"] + suggestion_columns[3:]),
            "random_follows": pd.concat([pd.DataFrame()] + random_follows, ignore_index=True)}


def share_explained(df_predictions):
    """Share of within-channel view differences explained on the test videos, pooled over (channel, split) groups
    with at least MIN_TEST videos; actual and predicted are both centered on the group's test average."""
    group = [df_predictions["channel_id"], df_predictions["split"]]
    actual = df_predictions["actual"] - df_predictions.groupby(group)["actual"].transform("mean")
    predicted = df_predictions["predicted"] - df_predictions.groupby(group)["predicted"].transform("mean")
    return 1 - ((actual - predicted) ** 2).sum() / (actual ** 2).sum()


def channel_share_explained(df_predictions):
    return pd.Series({channel_id: share_explained(df_channel) for channel_id, df_channel in df_predictions.groupby("channel_id")})


def views_gap(df_follows):
    """Per channel: average log views of the new videos that follow the advice more (top half) minus the bottom half,
    averaged over splits."""
    gaps = {}
    for channel_id, df_channel in df_follows.groupby("channel_id"):
        split_gaps = []
        for _, df_split in df_channel.groupby("split"):
            top = df_split["follow"] > df_split["follow"].median()
            if top.any() and (~top).any():
                split_gaps.append(df_split.loc[top, "y"].mean() - df_split.loc[~top, "y"].mean())
        if split_gaps:
            gaps[channel_id] = np.mean(split_gaps)
    return pd.Series(gaps)


def summarize(result):
    """Every section-7 metric for one backtest run."""
    gaps = views_gap(result["follows"])
    random_right = result["random_suggestions"].groupby("draw")["right"].mean()
    random_gaps = [views_gap(df_draw).mean() for _, df_draw in result["random_follows"].groupby("draw")]
    per_channel = channel_share_explained(result["predictions"])
    return {"channels": result["predictions"]["channel_id"].nunique(), "test_videos": len(result["predictions"]),
            "share_explained": share_explained(result["predictions"]),
            "median_channel_share_explained": per_channel.median(),
            "suggestions_checked": len(result["suggestions"]), "right_share": result["suggestions"]["right"].mean(),
            "random_right_share": random_right.mean(), "random_right_min": random_right.min(), "random_right_max": random_right.max(),
            "gap_mean_pct": np.expm1(gaps.mean()) * 100, "gap_median_pct": np.expm1(gaps.median()) * 100,
            "gap_positive_channels": int((gaps > 0).sum()), "gap_channels": len(gaps),
            "random_gap_mean_pct": np.expm1(np.mean(random_gaps)) * 100}


def tune(df_mart, features, df_info, specs, target=TARGET):
    """Share explained on the tuning slice (oldest 60% -> next 20%) for each model spec."""
    rows = []
    for spec in specs:
        result = backtest(df_mart, features, df_info, spec, TUNING_SPLITS, target=target, n_random=0)
        rows.append({**spec, "share_explained": share_explained(result["predictions"]),
                     "right_share": result["suggestions"]["right"].mean()})
    return pd.DataFrame(rows)


def ridge_specs():
    return [{"kind": "ridge", "alpha": alpha, "free_time": FREE_TIME} for alpha in RIDGE_GRID]


def enet_specs():
    return [{"kind": "enet", "alpha": alpha, "l1_ratio": l1_ratio, "free_time": FREE_TIME}
            for alpha in ENET_ALPHA_GRID for l1_ratio in ENET_L1_GRID]


def best_spec(df_tuning):
    row = df_tuning.loc[df_tuning["share_explained"].idxmax()]
    spec = {"kind": row["kind"], "alpha": float(row["alpha"]), "free_time": bool(row.get("free_time", False))}
    if row["kind"] == "enet":
        spec["l1_ratio"] = float(row["l1_ratio"])
    return spec


def residuals_over_time(df_mart, features, spec, target=TARGET):
    """Assumption 8 check. In sample: refit each channel on all its videos and keep the leftover error with the
    video's place in the timeline. Out of sample: the newest-20% backtest's leftover error (actual - predicted, not
    centered), which shows whether the straight-line time control carries forward."""
    spread = pooled_spread(df_mart[features], df_mart["channel_id"])
    rank = timeline_rank(df_mart)
    in_sample = []
    for channel_id, df_channel in df_mart.groupby("channel_id"):
        fit = fit_channel(df_channel[features], df_channel[target], spread, spec)
        in_sample.append(pd.DataFrame({"channel_id": channel_id, "published_at": df_channel["published_at"],
                                       "timeline": rank[df_channel.index], "residual": df_channel[target] - predict(fit, df_channel[features])}))
    return pd.concat(in_sample, ignore_index=True)


def refit_all(df_mart, features, df_info, spec, target=TARGET):
    """Final per-channel models on every video: slopes per unit and per step, top suggestions, typical video."""
    spread = pooled_spread(df_mart[features], df_mart["channel_id"])
    coefficient_rows, advice_rows, typical_rows = [], [], []
    for channel_id, df_channel in df_mart.groupby("channel_id"):
        fit = fit_channel(df_channel[features], df_channel[target], spread, spec)
        channel_title = df_channel["channel_title"].iloc[0]
        for feature in features:
            per_step = fit["slope"][feature] * df_info.loc[feature, "step"]
            coefficient_rows.append({"channel_id": channel_id, "channel_title": channel_title, "feature": feature,
                                     "label": df_info.loc[feature, "label"], "step": df_info.loc[feature, "step"],
                                     "slope_per_unit": fit["slope"][feature], "log_change_per_step": per_step,
                                     "pct_change_per_step": np.expm1(per_step) * 100,
                                     "varies_on_channel": bool(df_channel[feature].std() > 0),
                                     "candidate": bool(df_info.loc[feature, "candidate"])})
        lift, _ = pick_advice(fit["slope"], df_channel[features], df_info)
        for rank, feature in enumerate(lift.index):
            advice_rows.append({"channel_id": channel_id, "channel_title": channel_title, "rank": rank + 1, "feature": feature,
                                "label": df_info.loc[feature, "label"], "direction": "more" if lift[feature] > 0 else "less",
                                "log_change_per_step": lift[feature], "pct_change_per_step": np.expm1(lift[feature]) * 100,
                                "typical_value": df_channel[feature].median()})
        typical_rows.append({"channel_id": channel_id, "channel_title": channel_title, "videos": len(df_channel),
                             "median_log_views_day7": df_channel[target].median(),
                             **df_channel[features].median().to_dict()})
    return pd.DataFrame(coefficient_rows), pd.DataFrame(advice_rows), pd.DataFrame(typical_rows)
