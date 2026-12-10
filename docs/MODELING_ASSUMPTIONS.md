# Modeling setup, assumptions and decisions

The one place for how the final model works: data, features, model, testing, advice, assumptions, decisions. Update it
whenever one of these changes. Last updated: 2026-12-10 (scale-limit rule added to the advice; final numbers at the top of Results).

## Build status

*Updated by the machine doing the build (section 11). Newest entry on top.*

- 2026-12-10 (night), **final**: advice now respects the trait scale. A trait is not suggested as "more" when the
  channel's typical (median) video is already at the top of its scale (4 of 4, or yes for a yes/no trait), nor as "less"
  when it is at 0 (`SCALE_LIMITS` in `channel_model.py`). Before, First We Feast was told "more challenge" and "more
  taste test" though Hot Ones already scores 4 of 4. Final numbers are at the top of Results. "For Leo" answers applied
  as defaults (Leo can overturn any of them):
  1. Tie rule: ridge stays. With the scale fix elastic net minus ridge is -1.5 / +3.4 / +2.2 (newest 20% / three
     periods / pooled): a tie under every reading of the rule.
  2. Upload-date control stays penalized (`FREE_TIME = False`). Unpenalized was tried on the final setup: right 63.1% /
     60.0% (a tie), drift +30% instead of +47%, but share explained on the middle channel went negative (-2.0%).
  3. The app shows no predicted view counts: it shows the typical and last-10 day-7 views, and the change against the
     typical video.
  4. The 4-point tie threshold is stated in the report, with the random spread next to it.
  5. Middle-channel numbers are reported next to the pooled ones everywhere.

- 2026-12-10 00:30 UTC, rerun on the **2026-12-09** freeze (ingest landed 00:02 UTC): mart, notebook 15 and exports
  rebuilt; Results section updated. 3,594 videos (+12), day 7 recorded for 431. Same choices: general curve (+1.4
  points, tie), ridge 1,000, ridge over elastic net (+3.4 pooled, tie). Final: 13.3% / 14.3% explained, right 67.2% of
  64 / 61.9% of 189 vs random ~50%, middle-channel views gap +12% / +5%, still at chance when learning to 60% / 70%
  (48% / 48%), drift on the newest 20% still +47%. The entry below lists the 12-08 numbers. In "For Leo" item 1,
  elastic net is now +5.4 on three periods alone (-2.3 newest 20%, +3.4 pooled); item 2, unpenalized time gives right
  68.8% / 66.3% (+3.7 pooled, still a tie) and drift +30% / +15%.
- 2026-12-09 20:15 UTC, steps 2-6 (on the 12-08 snapshot; full numbers in "Results (day-7 setup)"):
  - Step 2: both curves unbiased on the check (error 6-12% general, 4-8% per-channel, 14-45 days back); the advice
    backtest ties (+1.5 points), so **general curve**. Mart table rebuilt with general-curve estimates.
  - Step 3: ridge penalty **1,000** (300 tied); elastic net alpha 1.0, lasso share 0.1. Ridge vs elastic net: -1.1 /
    +4.5 / +3.0 points (newest 20% / three periods / pooled), so **ridge**. Final: 13.2% / 14.3% explained (middle
    channel ~3%), right 66.7% of 63 / 61.2% of 188 vs random ~50%, views gap +11% / +5% on the middle channel.
  - Surprising: (1) the advice is at chance in the two middle windows (learn to 60% → 48% right, to 70% → 46%);
    (2) assumption 8 fails: the newest 20% beat the prediction by +47% on the median channel (20 of 23 channels), the
    same for recorded and estimated day 7, so it's real, not the curve.
  - Step 4: `notebooks/15_channel_advice.ipynb` executed, 5 figures `docs/figures/day7_*.png`. Step 5: exports in
    `dashboard/model/channel_*` (new names; the notebook-11 files `app.py` reads are untouched).
  - **For Leo:**
    1. Tie rule: the doc doesn't say which backtest decides. I pooled newest 20% + three periods (elastic net +3.0,
       a tie → ridge; +3.4 on 12-09). On three periods alone elastic net is +4.5 (+5.4 on 12-09), past 4. Ridge also
       explains more (13% vs 10%).
    2. The ridge penalty shrinks the upload-date control too. Unpenalized: drift +47% → +30%, advice 68% / 65% right
       (a tie), share explained ~1 point lower. One line to switch: `"free_time": True` in the spec.
    3. Predicted view counts in the app will run low for the next video (assumption 8). Anchor the level on the
       channel's recent videos, or add a curved time term; the advice itself is unaffected.
    4. The tie threshold (4 points) is smaller than the spread of the random draws (44-55% over three periods,
       34-64% on the newest 20%), so ties are the expected result for most comparisons at this sample size.
    5. Club 520 Podcast is 25% of rows and drives the pooled scaling and pooled share explained; the median channel
       is ~3%. Consider reporting the median channel too.
- 2026-12-09 20:15 UTC, step 1 (`src/model/build_dataset.py`, first build on the 12-08 snapshot): 3,582 tagged
  long-form videos, 23 channels (median 69 videos per channel, min 27, max 902 = Club 520 Podcast, a quarter of all
  rows). Day 7 recorded for 419 videos, estimated for 3,163; the estimates start from a snapshot at day 36 / 93 / 183 /
  272 / 328 (10th / 25th / 50th / 75th / 90th percentile). Made for kids is 0 and HD is 1 for every video, so both drop
  out. Panel cached in `data/model/` (gitignored).
- 2026-12-09 19:50 UTC, step 0 (preflight, Leo's Linux machine): branch `leotyang/model` created from
  `leotyang/pipeline` and pushed (SSH works without a password, with or without the keyring socket). `gh` is not
  installed (not needed for the build). `.env` and its key file are fine; BigQuery read works (latest snapshot
  2026-12-08) and write works (`youtube.mart_access_check` created and dropped). All Python packages are present in
  conda base (Python 3.14). The 2026-12-09 snapshot isn't in yet: the code is written against the latest date and
  rebuilt on 12-09 once the ingest lands.
- 2026-12-09: setup settled; build not started.

---

## 1. What we promise

> Based on your own past videos, these are the changes most worth trying in your next one.

- **Who it's for:** creators with at least 25 tagged long-form videos.
- **What it isn't:** a promise that a change *will* raise views, or by how much. Earlier tests supported the direction
  of the advice, not its size (section 9).

## 2. Decisions

| # | Decision | Date | Reason |
|---|---|---|---|
| 1 | Long-form only (over 180 s, up to 30 min) | 12-07 | Per-channel models explained 16% of the view differences among a channel's newest long-form videos, 2% for Shorts. Videos over 30 min were never tagged |
| 2 | One model per channel | 12-07 | The promise is about your own videos; it also predicted best (16% vs 10-14% for shared designs), and shared models learned nothing usable about unseen channels |
| 3 | Outcome: **views at day 7** (log scale) | 12-09 | Creators can check results a week after upload; videos only need to be 7 days old. Likes and comments can be added later the same way |
| 4 | Videos without a recorded day 7 get an **estimate** from a growth curve; general vs per-channel curve decided by a test (section 6) | 12-09 | Daily recording started mid-October; most older videos were first recorded long after day 7 |
| 5 | Filters: at least 7 days old, tagged, at least 25 qualifying videos per channel | 12-09 | 25 is the fewest that leaves 5 videos to test on in the newest 20%. Earlier, any minimum from 15 to 60 gave the same accuracy (63-66%) |
| 6 | Drop the 3 rare traits (prank, ASMR, haul: about 1% of long-form videos each); keep the other 76 | 12-09 | Too few videos to learn from |
| 7 | All video details go in; the penalty keeps weights small for features that don't help | 12-09 | Leo's call |
| 8 | **Upload date** as a time control | 12-09 | With every video measured at day 7, there's no age term to absorb channel growth. Newer videos averaged +36% more views than older ones on the middle channel |
| 9 | Ridge **vs elastic net**, decided by the backtest | 12-09 | Elastic net can zero out features and give a shorter list; with ~67 videos per channel for ~100 features, which features it keeps may be unstable. Test both |
| 10 | Test by time, per channel: learn from older videos, check on newer ones | 12-09 | That's how the advice is used. Channels change over time: a random split looked 50% better (24% vs 16% explained) |
| 11 | When two options score within 4 points on how often the advice points the right way, take the simpler one (general curve, ridge) | 12-09 | 4 points is the chance variation over about 179 suggestions |
| 12 | Steps for ranking: +1 point on a 0-4 trait, switch a yes/no trait, double the length, +10 title characters | 12-09 | All step rules tested tied (62-66% right); this one is easiest to explain |
| 13 | Freeze on the **2026-12-09** snapshot | 12-09 | All numbers are recomputed for day-7 views anyway; today's snapshot has the most videos |
| 14 | The modeling table lives in BigQuery (`youtube.mart_long_form_videos`), with a CSV copy | 12-09 | One row per video, queryable by the team; the "mart" layer of the pipeline |

## 3. Data: one row per video

**Sources** (BigQuery project `dso-585-project-16336`, dataset `youtube`):

| Table | Used for |
|---|---|
| `video_daily_snapshots` (one row per video per day) | Views on each day: day-7 views or the earliest recorded views. Only snapshots up to 2026-12-09 |
| `videos` | Video details (section 4) |
| `llm_tagged` | The 79 trait scores (first tagging of each video) |
| `analysis/human_vs_ai/human_vs_llm_by_trait.csv` | Trait category and tag-check group (trust / recalibrate / drop or redefine / too rare) |

**Filters:**
- over 180 s and at most 1,800 s;
- published at least 7 days before 2026-12-09;
- tagged;
- available on the freeze date;
- the channel has at least 25 such videos.

**Outcome, log(day-7 views):**
- **Recorded:** the video has snapshots on both sides of age 7. Interpolate log views at age exactly 7 (straight line in
  log age between the two nearest snapshots). If the nearest snapshots are more than 3 days apart (missed runs on Nov 8
  and Dec 1), treat the video as estimated.
- **Estimated:** the first snapshot is after day 7. Project back from the earliest snapshot (closest to day 7) with the
  chosen growth curve.
- Keep a column saying which, plus the age of the snapshot it came from.

## 4. Columns (features)

| Group | Features | Notes |
|---|---|---|
| Traits (76) | 79 traits minus prank, ASMR, haul | 0-4 scores as numbers; yes/no as 0/1 |
| Length | log2(duration_seconds) | +1 = double |
| Text | title length, description length (characters), number of tags | |
| Flags | captions, HD, licensed content, made for kids, paid placement | 0/1 |
| Upload time | night 0-6 / morning 6-12 / evening 18-24 (afternoon is the baseline); weekday (Monday is the baseline) | Same definitions as notebook 11 |
| YouTube category | One 0/1 column per category | Usually the same for a whole channel, so it drops out of that channel's model |
| Time control | Upload date in years | Not a suggestion; controls for channel growth |

**Left out:**
- **Channel-level columns** (subscribers, country, team labels): the same for every video on a channel, so a per-channel
  model can't learn from them.
- **Language, YouTube topic labels, thumbnails:** identifiers or not processed.
- **Tagging bookkeeping.**

**Features that can't be suggested still matter:** subject matter, the 21 unreliable traits and the time control stay in
as controls, so other features don't get credit for them. Which features the app may suggest is decided when building
the dashboard.

## 5. Model

- **One regression per channel:** log(day-7 views) = starting point + a slope for each feature.
- **Common scale:** divide every feature by its spread within channels: the standard deviation of (value − that
  channel's average), pooled over all channels and computed on the training rows. The penalty then treats all features
  alike. The starting point isn't penalized; equivalently, center features and outcome within the channel and fit without
  an intercept.
- **Ridge:** one penalty for every channel, chosen on the tuning slice (section 7). Under the old setup, 300 was best
  (sklearn `Ridge(alpha=...)` on centered, scaled features; grid 30 to 30,000).
- **Elastic net:** one penalty strength and one lasso share (`l1_ratio` from 0.1 to 0.9) for every channel, chosen on the
  same tuning slice. Note sklearn's `ElasticNet` divides the error by 2n, so its `alpha` is on a different scale from
  `Ridge`'s.
- **Features constant on a channel** contribute nothing to that channel's model.

## 6. Growth-curve test: general vs per-channel

**The two curves** (both fitted on long-form videos only, without the videos they're tested on):
- **General:** one curve for all videos, built from every video's day-to-day growth (notebook 08, option 1).
- **Per-channel:** the general curve times a channel factor, shrunk toward 1 (notebook 07, option 2).

**Test:**
1. Take videos with recorded day-7 views and also later snapshots.
2. Pretend only the later snapshot exists (at day 14, 21, 30 and 45), estimate day 7 back from it with each curve, and
   compare with the recorded day 7.
3. Fit the curves on other videos (5 folds grouped by video), so neither curve sees the video it's tested on.

**Metrics:**
1. **Typical error:** exp(median |log error|) − 1.
2. **Bias:** exp(mean log error) − 1, which shows whether a curve is consistently too high or too low.
3. **Effect on the advice:** rerun the full backtest (section 7) with each curve. This decides.

Report metrics 1 and 2 by how far back the estimate goes; `sample_test_pairs` and `summarize_projection` in
`src/model/analysis_tools.py` already compute them. Choose by metric 3, using the tie rule (decision 11).

**Limit:** recording started mid-October, so estimates can only be checked from about 50 days back. Most estimated videos
were first recorded at day 100-365, where only metric 3 says anything.

## 7. Testing: time-ordered backtest, per channel

Sort each channel's videos by upload date and rank them (percentile, ties broken by order).

| Use | Learn from | Check on |
|---|---|---|
| Tuning (penalty, elastic-net settings) | oldest 60% | next 20% |
| Final test | oldest 80% | newest 20% |
| Repeated test ("three periods") | first 50% / 70% / 85% | the next 20% / 15% / 15% |

Skip a channel in a split if it has fewer than 12 videos to learn from or fewer than 5 to check on.

**Metrics:**
- **Share of view differences explained:** on the test videos, both actual and predicted log views are centered on that
  channel's test average, then share explained = 1 − Σ(actual − predicted)² / Σ actual². Pool over channels with at least
  5 test videos. 0 = no better than guessing the channel's average for every video.
- **Right direction:** for each suggestion, the sign of the correlation between the feature and log views among the test
  videos matches the advice ("more" or "less"). Report the share right and how many suggestions were checked.
- **Random baseline:** 3 random candidates with a random "more" or "less", 10 draws.
- **Views gap:** score each test video by how closely it follows the 3 suggestions, i.e. Σ over the 3 suggestions of
  sign × (value − test mean) / training spread. Then compare the average log views of the top half against the bottom
  half. Report the average channel, the middle channel, and how many channels have a positive gap.

## 8. Advice (draft rules for the backtest; final rules after the build)

1. **Predicted change:** e^(slope per unit × step) − 1, with the steps from decision 12.
2. **Candidates:** traits that aren't subject matter and aren't "drop or redefine", plus length and title length.
3. Keep a candidate only if it varies on that channel: at least 5 videos on either side of the channel's median.
4. **Suggest the top 3** by size of predicted change, each marked "more" or "less".
5. **Scale limits** (added 2026-12-10): no "more" for a trait whose channel median is already 4 (or yes), no "less"
   for one whose median is 0.

**Still open, to decide from the build's results:**
- what the app may suggest;
- a "not enough evidence" rule;
- whether to show % sizes (proposed: no);
- the app's design.

## Results (day-7 setup)

**Final numbers (2026-12-09 freeze, general curve, ridge 1,000, penalized time control, scale limits).** These are the
numbers in the deck, the report and the app. The tables further down were computed before the scale-limit rule and
differ by a few points.

| | Newest 20% | Three periods | Pooled |
|---|---|---|---|
| Right direction | 64.6% (42 of 65) | 57.4% (109 of 190) | 59.2% (151 of 255) |
| Random advice (10 draws, range) | 50.2% (37.9-64.1) | 49.7% (44.3-55.9) | 49.8% (46.3-54.5) |
| Views gap, middle channel | +13.4% | +14.1% | |
| Views gap, average channel (channels positive) | +15.0% (17 of 23) | +15.6% (15 of 23) | |
| Views gap, random advice | -2.8% | -1.2% | |
| Share explained, pooled / middle channel | 13.3% / 3.3% | 14.3% / 3.0% | |

- Elastic net minus ridge: -1.5 / +3.4 / +2.2 points → ridge. Per-channel curve minus general: 0.0 / +2.6 / +2.0 → general.
- By split (learn up to): 50% → 69%, 60% → 54%, 70% → 42%, 80% → 65%, 85% → 59% right. The 60% and 70% windows are at
  or below chance.
- By rank: suggestion 1 right 53%, 2 62%, 3 57%. Longer videos suggested 35 times, right 69%.
- Example (First We Feast, 153 videos): longer videos +11.2% per doubling, more skit +5.4%, more gameplay +4.9% per
  trait point. Newest-20% check: learned from 122, tested on 31; length, skit and animation all pointed the right way.

Earlier numbers (before the scale-limit rule):

Built on branch `leotyang/model` by the always-on machine (section 11). Snapshot **2026-12-09** (first built on 12-08,
rerun when the 12-09 ingest landed; see Build status). Every number below comes from `notebooks/15_channel_advice.ipynb`, which
imports `src/model/` and was executed top to bottom. Figures: `docs/figures/day7_*.png`.

**Data** (`src/model/build_dataset.py` → `youtube.mart_long_form_videos`, `data/model/long_form_videos.csv`):
- 3,594 tagged long-form videos on 23 channels (median 69 per channel, min 27 Taylor Bell, max 907 Club 520 Podcast,
  which is a quarter of all rows); 105 features, 42 of which can be suggested.
- Day 7 **recorded** for 431 videos (12%), **estimated** for 3,163. The estimates start from a snapshot at day 36 / 93 /
  183 / 272 / 328 (10th / 25th / 50th / 75th / 90th percentile).
- Made for kids is 0 and HD is 1 on every video, so they drop out; licensed content is 1 on 99%.

**Growth curves** (fitted on 175,146 day-to-day pairs from 3,885 long-form videos on 49 channels):
- General curve: views at day 14 / 30 / 90 / 180 / 365 are ×1.10 / 1.18 / 1.30 / 1.44 / 1.64 of day 7.
- Per-channel factor k: median 1.09 (0.53-2.03); the shrinkage chosen by CV is 0.1, i.e. almost none.
- Estimating a recorded day 7 back from a later recorded day (5 folds by video):

| From day | Videos | General: error / bias | Per-channel: error / bias | No growth: error / bias |
|---|---|---|---|---|
| 14 | 395 | 6.0% / -0.1% | 4.0% / +0.2% | 7.3% / +9.5% |
| 21 | 331 | 8.8% / -0.7% | 5.9% / -0.2% | 10.7% / +13.6% |
| 30 | 246 | 11.3% / -1.0% | 7.3% / -0.6% | 13.3% / +17.2% |
| 45 | 96 | 12.1% / -0.8% | 7.9% / -0.2% | 16.9% / +21.0% |

- Effect on the advice (ridge, penalty tuned for each): right direction 67.2% vs 67.2% (newest 20%), 61.9% vs 63.8%
  (three periods); per-channel minus general = +1.4 points pooled. **Tie → general curve** (decision 11).
  Share explained is the same (13.3% / 14.3% vs 13.4% / 14.4%).
- Over the window (checked on the 12-08 build), estimates started from the earliest snapshot and from the freeze
  snapshot agree on average at every starting age (mean difference within ±0.02 log views): the curve is unbiased on
  average where it can be checked, but older estimates can't be checked against a recorded day 7.

**Penalty** (share explained on the tuning slice, oldest 60% → next 20%): ridge 30 → -0.007, 100 → 0.130,
300 → 0.198, **1,000 → 0.204**, 3,000 → 0.160, 10,000 → 0.092. Chosen: 1,000 (300 is close). Elastic net:
best alpha 1.0 with lasso share 0.1 (0.193); higher lasso shares do worse, and strong penalties zero out every feature.

**Ridge vs elastic net** (general curve):

| | Ridge, newest 20% | Ridge, three periods | Elastic net, newest 20% | Elastic net, three periods |
|---|---|---|---|---|
| Share explained (pooled) | 13.3% | 14.3% | 10.0% | 12.8% |
| Share explained (middle channel) | 3.3% | 3.0% | 2.0% | 1.1% |
| Right direction | 67.2% of 64 | 61.9% of 189 | 64.9% of 57 | 67.3% of 159 |
| Views gap: average / middle channel | +18% / +12% | +21% / +5% | +15% / +13% | +26% / +16% |
| Channels with a positive gap | 18 / 23 | 15 / 23 | 16 / 22 | 16 / 22 |

Elastic net minus ridge: -2.3 points (newest 20%), +5.4 (three periods), +3.4 pooled. **Tie → ridge** (see "For
Leo" in Build status: the doc doesn't say which backtest the rule uses).

**Final backtest of the chosen model (general curve, ridge 1,000) vs random advice:**
- Share explained 13.3% (newest 20%) / 14.3% (three periods); the middle channel only ~3%, so the pooled number leans
  on the big channels.
- Right direction 67.2% of 64 / 61.9% of 189; random advice 50.2% (10 draws, 38-64%) / 49.7% (44-56%).
- Views gap (follow more vs less): average channel +18% / +21%, middle channel +12% / +5%, positive on 18 / 15 of 23
  channels; random advice -3% / -1%.
- By split (learn up to this share of each channel's timeline): 50% → 69%, 60% → 48%, 70% → 48%, 80% → 67%, 85% → 66%
  right. The advice beats random in three of five windows and is at chance in the two middle ones.
- By rank (three periods): suggestion 1 right 57%, 2 64%, 3 65%.
- Most suggested: longer videos (top-3 on 10 of 23 channels in the final refit; right 79% of 29 times in the three
  periods). Taste test (88% of 8) and seasonal tie-in (78% of 9) also held up; travel / exploration (40% of 10)
  didn't, and animation (50% of 12) was a coin flip.

**Assumption 8 (straight-line channel growth) does not hold:**
- In sample, the leftover error is about -0.1 log views over the oldest 70% of each channel's timeline and +0.18 to
  +0.30 over the newest 30%.
- Out of sample, the newest 20% came in above the prediction on 20 of 23 channels (median channel +47%; three periods
  +26%). It's about the same for recorded and estimated day 7 (+0.38 to +0.48 log views), so it isn't the curve: recent
  videos really beat the trend. The old setup (views at the freeze date + log age) showed the same pattern at +14%, because
  log(age) also bends the time trend.
- Leaving the upload date **unpenalized** (the ridge penalty also shrinks it) cuts the drift to +30% / +15% and gives
  right direction 68.8% / 66.3% (+3.7 points pooled, a tie with the penalized version), share explained 12.3% / 13.5%. Kept as the doc
  specifies; listed for Leo.
- Effect: the advice metrics compare videos within each test set, so the drift doesn't change them. It does matter for
  any **predicted view count** in the app: predictions for the next video would run low unless they're anchored on the
  channel's recent videos.

**Exports** (`src/model/export_model.py` → `dashboard/model/channel_*`): every channel refit on all of its videos.
`channel_coefficients.csv` (every feature: slope per unit, log and % change per step, whether it varies and can be
suggested), `channel_advice.csv` (top 3 per channel with direction and the channel's typical value),
`channel_typical_video.csv` (median of each feature), `channel_features.csv` (labels, steps, triage),
`channel_model_info.json` (freeze date, model, penalty, curve, headline backtest numbers). The notebook-11 files that
the current `app.py` reads are untouched.

**Old numbers that changed** (section 9, old setup → day-7 setup): separate per-channel models 16% → 13% (newest 20%)
explained; advice right 62-66% → 67% (newest 20%) / 62% (three periods), random still ~50%; views gap on the middle
channel +6% → +12% (newest 20%), +1% to +9% → +5% (three periods); best penalty 300 → 1,000 (300 within 0.006);
rank 1-3 right 55-69% → 57-65%; newer videos +36% (middle channel, raw) → +47% above a model that already has the
upload-date control.

---

## 9. Evidence so far (old setup)

These results come from the 2026-12-06 snapshot, with total views as the outcome and log(age) as a control. Scripts are in
`analysis/model_exploration/`. They justify the decisions above; the build recomputes the main ones for day-7 views.

- **Model designs** *(day-7 setup: 13%, see Results)*: separate per channel 16%, shared + per-channel adjustment 14%, shared 10% explained (long-form,
  newest 20%). Shorts: 2/1/0%. Unseen channels: about 0%.
- **Advice** *(day-7 setup: 61-67%, see Results)*: right 62-66% of the time, vs 48-53% for random advice. Views gap on the middle channel +6% (newest 20%) and
  +1% to +9% (three periods), so we claim direction, not size.
- **Penalty** *(day-7 setup: 1,000 best, 300 tied; see Results)*:
  - share explained on the tuning slice: 100 → 0.19, **300 → 0.24**, 1,000 → 0.23, 3,000 → 0.17;
  - the advice barely changes between penalties 30 and 3,000 (59-68% right).
- **Number of suggestions** *(day-7 setup: ranks 1-3 right 58-64%)*: suggestions ranked 1-3 were right 55-69% of the time, those ranked 4-5 only 38-59%.
- **Time vs random split:** a random split explained 24% vs 16% for the time split, but the advice was the same (63% vs
  62%). Newest videos averaged +36% more views on the middle channel, higher on 83% of channels.
- **Notebook 11's general drivers:** only 5 of 20 held up on later-tagged videos.
- **The 21 "drop or redefine" traits** (compared with human tags on 23 videos):
  - median rank agreement with humans 0.28, vs 0.71 for trusted traits;
  - Gemini agrees with itself on a re-tag (0.86 vs 0.92), so the issue is definitions, not noise;
  - with only 23 videos, borderline traits (0.42-0.46) may be wrongly excluded.

## 10. Assumptions

| # | We assume | If wrong | Checked? |
|---|---|---|---|
| 1 | Past patterns on a channel continue | Advice goes stale | Partly: advice from older videos held on newer ones 62-66% of the time (old setup) |
| 2 | Nothing unmeasured moves together with a trait (topic, thumbnail, promotion) | A trait gets credit for something else | No. Needs an experiment; hence "worth trying" |
| 3 | Gemini's score reflects the real trait | We advise on Gemini's reading | Partly: 23 hand-tagged videos; the 21 worst traits are never suggested |
| 4 | Each point on the 0-4 scale counts the same | Steps over- or understated | Partly (notebook 06) |
| 5 | Traits work independently | Combinations missed | Partly: allowing combinations didn't help (notebook 11) |
| 6 | Effects are percentages, the same for big and small videos | Sizes off | No; we don't claim sizes |
| 7 | Day-7 estimates are accurate for videos first recorded long after day 7 | Noisy outcome for most videos | Up to 45 days back: 6-12% typical error, no bias (Results). Beyond that only the advice backtest, which tied between the two curves |
| 8 | Channel growth is a straight-line trend in upload date | Growth gets credited to traits | **Checked 12-09: doesn't hold.** Newest videos beat the trend (+47% median channel, out of sample); advice metrics unaffected, predicted levels are (Results) |
| 9 | One penalty suits every channel | Too much or too little caution on some | Partly: advice barely moved with the penalty |
| 10 | Our channels resemble other creators | Results don't carry over | No: the team picked them (median 4.9M subscribers) |

## 11. Prompt for the always-on machine

Copy everything in the block below into Claude Code on the always-on machine, started in the repo folder.

```text
You are building the final per-channel model for the youtube-engagement-insights repo (USC DSO 585). Leo is on a flight
and cannot answer questions or type passwords until the build is done. First run
`GIT_TERMINAL_PROMPT=0 git fetch origin && git checkout leotyang/pipeline && git pull`, so you have the latest files.
Everything you need is in docs/MODELING_ASSUMPTIONS.md (read it fully, then CLAUDE.md and TODO.md). The presentation is Thursday 2026-12-10,
so finish as soon as possible and push after every step.

PERMISSIONS FOR THIS BUILD (Leo pre-approved; they override the usual "ask before editing / pushing"):
- Write code straight into the repo, commit after each step, and push branch leotyang/model.
- Never push or merge to main, never touch leotyang/pipeline, never force-push.
- BigQuery only: no Gemini / Vertex AI calls, never run `gh workflow run` or start any GitHub workflow, don't edit
  src/youtube-ingest/, src/tag/ or .github/. Only create or replace BigQuery tables you create (youtube.mart_*).
- Never commit .env, keys or other secrets.
- Leo's code style applies: simple Python (pandas, numpy, sklearn, matplotlib), DataFrames prefixed df_, no comments
  that just restate the code, descriptive loop names, short markdown headers only in notebooks.

NEVER BLOCK ON A PROMPT: set GIT_TERMINAL_PROMPT=0 and GIT_SSH_COMMAND="ssh -o BatchMode=yes" for every git command.
If something needs a password, it has failed: record it and move on.

STEP 0. PREFLIGHT (write the results under "Build status" in docs/MODELING_ASSUMPTIONS.md before anything else)
1. git fetch origin; check out leotyang/pipeline and pull; create leotyang/model from it.
2. GitHub push without a password: run `ssh -o BatchMode=yes -T git@github.com`. If it fails, retry with
   SSH_AUTH_SOCK=/run/user/1000/gcr/ssh. If the remote is https, check `gh auth status`. Then actually push:
   `git push -u origin leotyang/model`. If every way fails, keep committing locally, say so in Build status, continue.
3. gh CLI works (`gh run list --limit 3`).
4. BigQuery: .env exists and its GOOGLE_APPLICATION_CREDENTIALS file exists. Run
   `SELECT MAX(snapshot_date) FROM youtube.video_daily_snapshots`. Check write access by creating and then dropping
   youtube.mart_access_check. If BigQuery read access fails, stop: write it in Build status and push.
5. Python packages: pandas, numpy, scikit-learn, google-cloud-bigquery, db-dtypes, python-dotenv, matplotlib, nbformat,
   nbconvert, ipykernel. Install missing ones with pip into the active environment and note it.
6. Freeze date 2026-12-09: if that partition isn't in video_daily_snapshots yet, today's ingest hasn't run (it usually
   finishes between 17:00 and 23:00 UTC). Write the code first and check again. If it's still missing at 2026-12-10
   03:00 UTC, freeze on the latest date available and record that.

STEP 1. DATA TABLE: src/model/build_dataset.py
One row per video, following sections 3-4 of the doc. Write BigQuery table youtube.mart_long_form_videos (replace the
whole table on each run, so reruns are safe) and data/model/long_form_videos.csv. Columns: video and channel ids and
titles, published_at, freeze date, all features, log day-7 views, day7_source (recorded / estimated), the age of the
snapshot used. First build it with recorded day 7 only, plus the earliest snapshot for the others; step 2 fills in the
estimates. Report counts: videos, channels, recorded vs estimated, and how far back the estimates go.

STEP 2. GROWTH-CURVE TEST (doc section 6)
Fit the general and per-channel curves (see notebooks 07 and 08 and src/model/analysis_tools.py), compute the
estimation error and bias by distance, then run the full backtest with each curve. Pick by the tie rule (decision 11).
Fill in the estimates in the mart table with the chosen curve.

STEP 3. MODEL AND BACKTEST: src/model/channel_model.py
Functions to fit one channel (ridge or elastic net), tune on the tuning slice, run the backtests (newest 20% and three
periods), compute every metric in section 7 including the random baseline, and pick advice (section 8). Compare ridge
and elastic net; pick by the tie rule. Also plot leftover error against upload date to check assumption 8. The scripts
in analysis/model_exploration/ show how the old tests were defined: re-implement cleanly, don't exec notebook cells.

STEP 4. PROOF NOTEBOOK: notebooks/15_channel_advice.ipynb
It imports src/model, reproduces every number from steps 1-3 (counts, curve test, penalty choice, ridge vs elastic net,
backtest table vs random, views gap, a few channels' top 3 with their own example videos), with a few clear charts.
Execute it top to bottom so the outputs are saved.

STEP 5. EXPORTS FOR THE APP: dashboard/model/
Refit on all of each channel's videos. Save per-channel coefficients for every feature (per unit and per step), each
channel's top 3 suggestions, each channel's typical video (median of each feature), and a small json with the freeze
date, model type and penalty. Don't build the dashboard page; Leo decides what it shows.

STEP 6. WRITE-UP
Add a "Results (day-7 setup)" section to docs/MODELING_ASSUMPTIONS.md with every new number, and mark which old
numbers changed. Update the Build status, the CLAUDE.md status log (newest on top) and TODO.md. Commit and push.

THROUGHOUT
- After each step: commit, push, and add a line to Build status (what's done, key numbers, anything surprising).
- If a choice comes up that the doc doesn't settle, take the simpler option, write the question under Build status as
  "For Leo", and keep going.
- When a result looks wrong (e.g. explained share far from the old 16%, advice near 50%), check the code before
  reporting it, and report it either way.
```
