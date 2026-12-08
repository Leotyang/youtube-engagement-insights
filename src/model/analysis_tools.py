"""Helpers shared by the age-option notebooks (08-10) and the trait-signal notebooks (11-13).

Every option notebook writes one target table (video_id + normalized log views / log likes); notebooks 11-13 read those
tables and measure trait signal the same way for each, so the options are compared on identical yardsticks."""
import numpy as np
import pandas as pd
from sklearn.linear_model import RidgeCV
from sklearn.model_selection import KFold
from sklearn.preprocessing import StandardScaler

SHORTS_MAX_SECONDS = 60
N_FOLDS = 5
ALPHAS = np.logspace(-2, 4, 25)
START_AGE_BANDS = [1, 3, 7, 14, 30, 90, 400]


def latest_snapshot_date(client):
    return str(client.query("SELECT MAX(snapshot_date) AS d FROM youtube.video_daily_snapshots").to_dataframe()["d"].iloc[0])


def load_panel(client, first_snapshot, snapshot_date):
    """One row per video per snapshot day, with log views (lv) and log likes (ll, NaN where likes are hidden)."""
    df_panel = client.query(f"""
    SELECT s.video_id, s.channel_id, c.snippet_title AS channel_title, s.snapshot_date, s.snapshot_at, s.age_days,
           s.view_count, s.like_count, v.duration_seconds
    FROM youtube.video_daily_snapshots s
    JOIN youtube.videos v ON v.id = s.video_id
    JOIN youtube.channels c ON c.id = s.channel_id
    WHERE s.snapshot_date BETWEEN '{first_snapshot}' AND '{snapshot_date}' AND s.is_available
    """).to_dataframe().sort_values(["video_id", "snapshot_at"]).reset_index(drop=True)
    df_panel["snapshot_date"] = pd.to_datetime(df_panel["snapshot_date"])
    df_panel["lv"] = np.log1p(df_panel["view_count"].astype(float))
    df_panel["ll"] = np.log1p(df_panel["like_count"].astype(float))
    return df_panel


def load_tagged(client, snapshot_date, trait_columns):
    """Tagged videos (first tagging only, tagged by snapshot_date) with the metadata the base model uses."""
    df_tagged = client.query(f"""
    WITH tagged AS (SELECT * EXCEPT(tag_rank) FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY id ORDER BY tagged_at) AS tag_rank
                                                    FROM youtube.llm_tagged WHERE DATE(tagged_at) <= '{snapshot_date}') WHERE tag_rank = 1)
    SELECT {", ".join("t." + column for column in trait_columns)}, t.id AS video_id, v.snippet_channelId AS channel_id,
           v.snippet_publishedAt AS published_at, v.duration_seconds, v.snippet_title AS title,
           v.snippet_description AS description, v.snippet_tags AS tags, v.contentDetails_caption AS caption,
           v.paidProductPlacementDetails_hasPaidProductPlacement AS paid_placement
    FROM tagged t
    JOIN youtube.videos v ON v.id = t.id
    ORDER BY t.id""").to_dataframe().dropna(subset=trait_columns).reset_index(drop=True)
    df_tagged[trait_columns] = df_tagged[trait_columns].astype(float)
    return df_tagged


def base_features(df_tagged):
    """Video metadata + channel dummies: the model the traits are added to. Rows line up with df_tagged."""
    published_local = df_tagged["published_at"].dt.tz_convert("America/Los_Angeles")
    df_meta = pd.DataFrame({
        "log_duration": np.log1p(df_tagged["duration_seconds"].astype(float)),
        "hour_sin": np.sin(2 * np.pi * published_local.dt.hour / 24),
        "hour_cos": np.cos(2 * np.pi * published_local.dt.hour / 24),
        "title_length": df_tagged["title"].fillna("").str.len(),
        "description_length": np.log1p(df_tagged["description"].fillna("").str.len()),
        "n_tags": df_tagged["tags"].fillna("").apply(lambda tags: len([tag for tag in tags.split("|") if tag])),
        "has_caption": (df_tagged["caption"] == "true").astype(float),
        "paid_placement": df_tagged["paid_placement"].fillna(False).astype(float),
        "short": (df_tagged["duration_seconds"] <= SHORTS_MAX_SECONDS).astype(float),
    }, index=df_tagged.index)
    df_weekday = pd.get_dummies(published_local.dt.day_name(), prefix="weekday", drop_first=True, dtype=float)
    df_channel = pd.get_dummies(df_tagged["channel_id"], prefix="channel", drop_first=True, dtype=float)
    return pd.concat([df_meta, df_weekday, df_channel], axis=1)


def cv_r2(df_X, y, n_repeats=3):
    """Cross-validated R2 (5 folds x n_repeats, ridge on standardized columns, alpha chosen inside each training fold)."""
    scores = []
    for repeat in range(n_repeats):
        predicted = np.zeros(len(y))
        for train, test in KFold(N_FOLDS, shuffle=True, random_state=repeat).split(df_X):
            keep = df_X.columns[df_X.iloc[train].std() > 0]
            scaler = StandardScaler().fit(df_X.iloc[train][keep])
            model = RidgeCV(alphas=ALPHAS).fit(scaler.transform(df_X.iloc[train][keep]), y[train])
            predicted[test] = model.predict(scaler.transform(df_X.iloc[test][keep]))
        scores.append(1 - ((y - predicted) ** 2).sum() / ((y - y.mean()) ** 2).sum())
    return np.mean(scores)


def shuffle_within_channel(df_traits, channel_ids, rng):
    """Each channel keeps its own mix of trait scores, but they are dealt to its videos at random."""
    df_shuffled = df_traits.copy()
    for channel_rows in pd.Series(np.arange(len(channel_ids))).groupby(np.asarray(channel_ids)).indices.values():
        df_shuffled.iloc[channel_rows] = df_traits.iloc[rng.permutation(channel_rows)].to_numpy()
    return df_shuffled


def trait_signal(df_traits, df_base, y, channel_ids, rng, n_shuffles=10, n_repeats=3):
    """CV R2 of base, base + traits, and base + traits shuffled within channel (n_shuffles times).
    gain_pps = R2 gain from the real traits; the shuffled gains give the noise band a trait-free set of the same
    size and channel mix produces. within_share = gain as a share of the variance the base model leaves unexplained."""
    r2_base = cv_r2(df_base, y, n_repeats)
    r2_traits = cv_r2(pd.concat([df_traits, df_base], axis=1), y, n_repeats)
    shuffled_gains = [(cv_r2(pd.concat([shuffle_within_channel(df_traits, channel_ids, rng), df_base], axis=1), y, n_repeats) - r2_base) * 100
                      for shuffle in range(n_shuffles)]
    return {"videos": len(y), "channels": len(set(channel_ids)), "traits": df_traits.shape[1],
            "r2_base": r2_base, "r2_traits": r2_traits, "gain_pps": (r2_traits - r2_base) * 100,
            "shuffled_gain_mean_pps": np.mean(shuffled_gains), "shuffled_gain_max_pps": np.max(shuffled_gains),
            "shuffled_gain_sd_pps": np.std(shuffled_gains, ddof=1),
            "within_share_pct": (r2_traits - r2_base) / (1 - r2_base) * 100}


def residualize(df_base, values):
    """Least-squares residuals of each column of values on the base model (with an intercept)."""
    X = np.column_stack([np.ones(len(df_base)), df_base.to_numpy(dtype=float)])
    coefficients = np.linalg.lstsq(X, values, rcond=None)[0]
    return values - X @ coefficients


def bh_qvalues(p_values):
    """Benjamini-Hochberg q-values: the false discovery rate at which each test would just count as significant."""
    p_values = np.asarray(p_values, dtype=float)
    order = np.argsort(p_values)
    ranked = p_values[order] * len(p_values) / np.arange(1, len(p_values) + 1)
    q_sorted = np.minimum.accumulate(ranked[::-1])[::-1]
    q_values = np.empty(len(p_values))
    q_values[order] = np.minimum(q_sorted, 1)
    return q_values


def permutation_tests(df_traits, df_base, y, channel_ids, rng, n_permutations=5000, min_channel_videos=15):
    """One trait at a time, controlling for metadata and channel (Freedman-Lane permutation test).
    Both y and the trait are residualized on the base model, so the slope equals the trait's coefficient in
    y ~ base + trait. The null shuffles y's residuals within channel. effect_pct = % change in the target per trait
    point. sign_agreement = share of channels (>= min_channel_videos videos, trait varies) whose own slope has the
    pooled sign."""
    channel_ids = np.asarray(channel_ids)
    y_res = residualize(df_base, np.asarray(y, dtype=float))
    X_res = residualize(df_base, df_traits.to_numpy(dtype=float))
    sum_squares = (X_res ** 2).sum(axis=0)
    slope = X_res.T @ y_res / sum_squares
    channel_rows = list(pd.Series(np.arange(len(y))).groupby(channel_ids).indices.values())
    exceed = np.zeros(df_traits.shape[1])
    null_slopes = []
    for chunk_start in range(0, n_permutations, 500):
        Y_perm = np.empty((len(y), 500))
        for column in range(500):
            permuted = np.empty(len(y), dtype=int)
            for rows in channel_rows:
                permuted[rows] = rng.permutation(rows)
            Y_perm[:, column] = y_res[permuted]
        perm_slopes = (X_res.T @ Y_perm) / sum_squares[:, None]
        exceed += (np.abs(perm_slopes) >= np.abs(slope)[:, None]).sum(axis=1)
        null_slopes.append(perm_slopes)
    null_sd = np.concatenate(null_slopes, axis=1).std(axis=1)
    p_values = (exceed + 1) / (n_permutations + 1)
    agreement = []
    for trait_number in range(df_traits.shape[1]):
        signs = []
        for rows in channel_rows:
            if len(rows) >= min_channel_videos and X_res[rows, trait_number].std() > 1e-9:
                signs.append(np.sign(X_res[rows, trait_number] @ y_res[rows]))
        agreement.append(np.mean(np.array(signs) == np.sign(slope[trait_number])) if signs else np.nan)
    df_out = pd.DataFrame({"trait": df_traits.columns, "slope": slope, "slope_null_sd": null_sd,
                           "effect_pct": (np.exp(slope) - 1) * 100,
                           "effect_low_pct": (np.exp(slope - 1.96 * null_sd) - 1) * 100,
                           "effect_high_pct": (np.exp(slope + 1.96 * null_sd) - 1) * 100,
                           "z": slope / null_sd, "p": p_values, "q": bh_qvalues(p_values),
                           "sign_agreement": agreement, "share_nonzero": (df_traits > 0).mean().to_numpy()})
    return df_out.sort_values("p").reset_index(drop=True)


def channel_folds(channel_ids, seed=585):
    """Channel -> fold number, the same in every notebook (sorted channels, fixed seed)."""
    channels = sorted(set(channel_ids))
    return dict(zip(channels, np.random.default_rng(seed).permutation(len(channels)) % N_FOLDS))


def sample_test_pairs(df_panel, value_column, horizons, rng):
    """For each video and horizon h: one randomly chosen pair of its observed snapshots exactly h days apart
    (start age >= 1, start value > 0). Neither end needs the days in between, so a missed run drops nothing."""
    df_values = df_panel[df_panel[value_column].notna()][["video_id", "channel_id", "snapshot_date", "age_days", value_column]]
    sampled = []
    for horizon in horizons:
        df_windows = df_values.merge(df_values[["video_id", "snapshot_date", "age_days", value_column]].assign(
            snapshot_date=lambda df: df["snapshot_date"] - pd.Timedelta(days=horizon)), on=["video_id", "snapshot_date"], suffixes=["_start", "_end"])
        df_windows = df_windows[(df_windows["age_days_start"] >= 1) & (df_windows[f"{value_column}_start"] > 0)]
        df_windows = df_windows.assign(draw=rng.random(len(df_windows))).sort_values("draw").drop_duplicates("video_id")
        sampled.append(df_windows.drop(columns="draw").assign(horizon=horizon))
    df_test = pd.concat(sampled, ignore_index=True)
    df_test["actual"] = df_test[f"{value_column}_end"] - df_test[f"{value_column}_start"]
    df_test["start_band"] = pd.cut(df_test["age_days_start"], START_AGE_BANDS + [10000], right=False)
    return df_test


def summarize_projection(df_test, methods):
    """Typical error = exp(median |log error|) - 1 and bias = exp(mean log error) - 1, in %, by horizon x start-age band,
    plus the 10th and 90th percentile of the log error (the prediction band). One row per horizon also covers all bands."""
    rows = []
    for (horizon, band), df_group in df_test.groupby(["horizon", "start_band"], observed=True):
        rows.append(_projection_row(df_group, methods, horizon, str(band)))
    for horizon, df_group in df_test.groupby("horizon"):
        rows.append(_projection_row(df_group, methods, horizon, "all"))
    return pd.DataFrame(rows)


def _projection_row(df_group, methods, horizon, band):
    row = {"horizon": horizon, "start_band": band, "videos": len(df_group)}
    for method in methods:
        error = df_group[method] - df_group["actual"]
        row[f"{method}_error_pct"] = (np.exp(error.abs().median()) - 1) * 100
        row[f"{method}_bias_pct"] = (np.exp(error.mean()) - 1) * 100
        row[f"{method}_p10_pct"] = (np.exp(error.quantile(0.1)) - 1) * 100
        row[f"{method}_p90_pct"] = (np.exp(error.quantile(0.9)) - 1) * 100
    return row


def ridge_coefficients(df_traits, df_base, y, n_repeats=4):
    """All traits together: ridge on standardized traits + base, refit on every training fold (5 folds x n_repeats).
    Returns one row per fit with each trait's coefficient converted back to log-target change per trait point, so
    the spread across fits shows how stable each coefficient is."""
    df_X = pd.concat([df_traits, df_base], axis=1)
    fits = []
    for repeat in range(n_repeats):
        for train, test in KFold(N_FOLDS, shuffle=True, random_state=100 + repeat).split(df_X):
            keep = df_X.columns[df_X.iloc[train].std() > 0]
            scaler = StandardScaler().fit(df_X.iloc[train][keep])
            model = RidgeCV(alphas=ALPHAS).fit(scaler.transform(df_X.iloc[train][keep]), y[train])
            per_point = pd.Series(model.coef_ / scaler.scale_, index=keep)
            fits.append(per_point.reindex(df_traits.columns))
    return pd.DataFrame(fits).reset_index(drop=True)


def coefficient_stability(df_fits):
    """Per trait: mean coefficient (as % per trait point), its spread, and the share of fits with the majority sign."""
    mean = df_fits.mean()
    same_sign = (np.sign(df_fits) == np.sign(mean)).mean()
    return pd.DataFrame({"ridge_pct_per_point": (np.exp(mean) - 1) * 100, "ridge_sd": df_fits.std(),
                         "ridge_sign_stability": same_sign, "ridge_rank": mean.abs().rank(ascending=False)})
