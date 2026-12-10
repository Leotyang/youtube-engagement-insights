---
title: "What Should I Try in My Next Video? Per-Channel Advice for YouTube Creators"
subtitle: "DSO 585 Data-Driven Consulting, final report"
date: "December 10, 2026"
---

# 1. Executive decision summary

**Recommendation.** Offer creators a per-channel "what to try next" tool, framed as experiments, and run an 8-week pilot
with 5 to 10 creators to measure the real gain in views.

**What the tool does.** For a channel with at least 25 long-form videos, it learns from the channel's own past videos which
content choices went with more views one week after upload. It then shows the three changes most worth trying in the next
video: for example, for First We Feast (Hot Ones), longer videos (+11% day-7 views per doubling), more skit (+5% per trait
point) and more gameplay (+5% per trait point).

**Evidence.** We tested the tool the way it would be used: learn from each channel's older videos, then check on its newer
ones, which the model never saw.

- The top-3 advice pointed the right way 65% of the time on the newest 20% of each channel's videos, and 57% over three
  earlier periods (59% pooled). Three random changes score about 50%.
- New videos that followed the advice more closely got 13% more views at day 7 than those that followed it less, on the
  middle channel. Random advice gives −3%.

**Most important limitations.**

- These are patterns, not proven causes.
- The features explain only about 3% of view differences on the middle channel, so the direction of a change is better
  supported than its size.
- Each channel's newest videos beat the model's time trend by about 47%, so the tool never forecasts view counts.
- The 23 channels were hand-picked and are mostly large.

**Expected value (illustration).** For a creator with 100,000 day-7 views per video and two videos a week, a 2% gain is
worth about $600 to $1,000 a year in ad revenue, and the backtest's 13% about $3,700 to $6,200. Running cost is about $0.01
of AI tagging per video. The pilot would replace these scenarios with a measured number.

# 2. Business model and stakeholder problem

**The business.** Independent YouTube creators earn mostly from views: ad revenue (roughly $3 to $5 per 1,000 views for
the creator, depending on the niche), sponsorships priced on expected views, and audience growth that compounds both.
Their main decision is what to make next, and they make it one video at a time.

**The vague problem.** "How can creators use audience preference data to make videos that get more views and
engagement?"

**Why it matters.**

- Every upload is a bet on length, format, tone and hooks.
- YouTube Studio reports what happened to each video (views, retention, traffic sources) but not which choices drove it.
- Advice from courses, other creators and chatbots is generic.
- Our data shows why generic advice is weak: the channel itself explains about 70% of the differences in views between
  videos. A tip that works on average across channels can still be wrong for one channel.

**How it evolved.** We first tried to explain views across all channels (one model, 79 traits), and spent several weeks
controlling for video age. Two findings moved us to per-channel advice:

1. Shared models learned little that carried over to unseen channels.
2. Drivers found on early tagged videos mostly did not replicate on later ones (5 of 16 for Shorts, 5 of 20 for long-form).

Section 5.6 has the history.

## 2.1 Literature and industry review

| Finding | Source | What we took from it |
|---|---|---|
| Early view counts track long-run popularity closely (log scale) | Szabo and Huberman (2010), *Predicting the popularity of online content*, Communications of the ACM 53(8) | Views at day 7 is a fair, early outcome |
| High-arousal content (awe, anger, anxiety) is shared more | Berger and Milkman (2012), *What makes online content viral?*, Journal of Marketing Research 49(2) | Tag tone, emotion and hooks, not only metadata |
| YouTube's recommender ranks videos by predicted watch time | Covington, Adams and Sargin (2016), *Deep neural networks for YouTube recommendations*, RecSys | Length and format can move views; length is a lever |
| Ridge regression shrinks coefficients to cope with many correlated features | Hoerl and Kennard (1970), Technometrics 12(1) | One ridge per channel: ~100 features, as few as 27 videos |
| Forecasts are evaluated on data later than the training data | Hyndman and Athanasopoulos (2021), *Forecasting: Principles and Practice*, 3rd ed. | Time-ordered backtests, never a random split |

**Industry.** YouTube Studio reports per-video views, retention and traffic sources; since 2024 its Test and Compare
feature A/B tests thumbnails (and later titles). vidIQ and TubeBuddy focus on search keywords, titles, tags and competitor
statistics. Courses and AI chatbots give general tips. None ties a creator's own content choices to their own views and
tests that advice on later uploads, which is the gap this project fills. The built-in A/B testing also shows creators
already accept "try one change, then check", which is how we frame the tool.

# 3. Precise problem statement

| Item | Definition |
|---|---|
| Decision owner | The creator: what to change in the next long-form video |
| Unit of analysis | One long-form video (over 3 minutes, up to 30 minutes) on one channel |
| Outcome | log(1 + views at day 7). A creator can judge a video a week after upload, and it puts old and new videos on the same footing |
| Levers | 42 features the creator controls: 40 content traits (format, tone, production, audience hooks) and 2 metadata (length, title length). Subject matter is never suggested: it is the creator's niche |
| Promise | "Based on your own past videos, these are the changes most worth trying in your next one." Not a promise that a change will raise views, or by how much |
| Baseline | Three random changes (from the same 42) with random signs: the advice a creator would get by guessing. It scores about 50% |
| Success criteria | (1) Top-3 advice points the right way clearly more often than random on newer videos. (2) Videos that follow the advice more closely get more views than those that don't. (3) Every number reproducible from a frozen snapshot |
| Constraints | Public data only (YouTube Data API: lifetime counts, no watch time or demographics); a $300 cloud credit; daily tracking started October 15, 2026; four months from scoping to delivery |
| Out of scope | Shorts (per-channel models explained 2% of view differences); videos over 30 minutes (never tagged); likes and comments as outcomes (possible later with the same code); causal claims |

# 4. Data and context assessment

## 4.1 Sources

| Source | What we take | Rights and access |
|---|---|---|
| Team Google Sheet, tab "Channel Selection" | 53 channel URLs chosen by the team | Ours; read by a service account |
| Team Google Sheet, tab "Content Traits" | 79 trait definitions in 5 groups (Format, Subject Matter, Tone and Emotion, Production, Audience Hooks); scale 0-4 or yes/no | Ours |
| YouTube Data API v3 (API key) | Channel and video details (title, description, tags, duration, captions, category, paid placement, upload time); lifetime view, like and comment counts | Public data under the YouTube API terms; quota 10,000 units a day, we use ~300 |
| Gemini 3.1 Flash-Lite on Vertex AI | Watches each video from its YouTube URL and scores the 79 traits | Paid per token from the course credit (~$132 in total, ~$0.01 a video) |
| 23 videos hand-tagged by the team | Human scores on the same 79 traits, to check the AI | Ours |

## 4.2 Pipeline and storage


Two GitHub Actions jobs run every night (`.github/workflows/`):

1. **`src/youtube-ingest/ingest.py`** (09:00 UTC) reads the channel list from the sheet and pulls every video of those
   channels uploaded in the past year. It upserts the `channels` and `videos` tables (latest details) and overwrites
   today's partition of `video_daily_snapshots` (one row per video per day) and `channel_daily_snapshots`. Overwriting
   the day's partition makes reruns idempotent, so a missed night can be replayed.
2. **`src/tag/tag_videos.py`** (10:00 UTC) sends videos not yet tagged (30 minutes or less) to Gemini with the trait
   definitions and a JSON response schema, and appends the scores to `llm_tagged`. A hash of the trait list blocks
   tagging if the definitions change, so every video is scored against the same definitions. A one-off backfill
   (`src/tag/backfill_tags.py`, November 27 to 30) tagged the backlog.

Everything lives in BigQuery (project `dso-585-project-16336`, dataset `youtube`). The modeling table
`youtube.mart_long_form_videos` (one row per video) is built from these tables by `src/model/build_dataset.py`.

As of the December 9 freeze, the pipeline held:

| Table | Rows |
|---|---|
| `channels` | 53 |
| `videos` | 15,025 |
| `video_daily_snapshots` | 688,624, over 49 days (Oct 15 to Dec 9; Nov 8 and Dec 1 missed) |
| `llm_tagged` | 13,680 |

## 4.3 Quality, relevance and representativeness

- **Timeliness.** Daily snapshots began on October 15, 2026, so most videos were first seen long after day 7. Only 431
  of the 3,594 modeled videos have day 7 recorded directly; the rest are estimated (section 5.2, tested in 6.1).
- **Missed runs.** No snapshot exists for November 8 and December 1 (GitHub skipped the schedule). Day 7 is read only
  when the snapshots on either side are at most 3 days apart.
- **AI tag quality.** Checked against 23 hand-tagged videos:
  - Gemini puts traits in roughly the same order as humans within a video (rank agreement 0.69).
  - Its exact 0-4 scores match only 63% of the time, no better than scoring everything 0.
  - It agrees with itself 88% of the time on a re-tag, so it is consistent rather than noisy.
  - Grouping traits by agreement gives 26 "trust", 26 "recalibrate" (right order, wrong level), 23 "drop or redefine" and
    1 too rare to judge. Only trust and recalibrate traits can become advice.
- **Model choice for tagging.** On the same 23 videos:
  - Gemini 3.1 Pro matched humans slightly better (69% vs 63% exact) at about 10 times the cost, over $1,000 to re-tag
    everything.
  - Gemini 3.8 Flash over-flagged traits.
  - We kept Flash-Lite.
- **Representativeness.** The channels are the team's picks: median 4.9 million subscribers, several of them media
  companies (First We Feast, Architectural Digest, triple j). Results may not carry over to small independent creators.
- **Privacy.** Public video data only; no viewer-level or personal data.

## 4.4 The modeling table

Filters on the December 9 snapshot:

- tagged;
- over 180 seconds and at most 1,800 seconds;
- published at least 7 days before December 9;
- still available;
- on a channel with at least 25 such videos.

That leaves **3,594 videos from 23 channels**, from 27 videos (Taylor Bell) to 907 (Club 520 Podcast), median 69.

**Features (105):**

| Group | Features | Can be suggested |
|---|---|---|
| Traits | 76 (79 minus 3 present in about 1% of videos: prank, ASMR, haul), as 0-4 numbers or 0/1 | 40 |
| Length and text | log2(duration), title length, description length, number of tags | 2 (length, title length) |
| Flags | captions, HD, licensed content, made for kids, paid placement | none |
| Upload time | night, morning or evening (afternoon is the baseline); weekday (Monday is the baseline) | none |
| YouTube category | 10 dummies | none |
| Time control | upload date in years | none |


# 5. Analytics formulation

## 5.1 Outcome: views at day 7

- **Recorded:** read off the straight line in log age between the snapshots just before and just after day 7.
- **Estimated:** for videos first seen later, the earliest snapshot is moved back to day 7 with a growth curve.

![Growth curve: one curve for every long-form video (left); the Penélope Cruz Hot Ones episode, first seen at day 105, moved back to an estimated 950,595 views at day 7 (right).](figures/final_growth_curve.png)

## 5.2 Growth curve

The curve G(age) is piecewise linear, with a knot at every day up to 30 and wider spacing to day 450. It is fitted by least
squares on 175,146 day-to-day changes in log views from 3,885 long-form videos.

- **Reading it:** a typical video has 0.56 of its day-7 views on day 1, 1.18 times by day 30, 1.44 times by day 180 and
  1.64 times by day 365.
- **Alternative tested:** a curve per channel, the shared curve times a channel factor k shrunk toward 1 (k from 0.53 to
  2.03, shrinkage chosen by cross-validation).

## 5.3 Model: one ridge regression per channel

For each channel separately:

log(1 + views at day 7) = channel average + Σ slope × (feature − channel average)

- **Scaling.** Features are divided by their spread within channels (the standard deviation of value minus channel
  average, pooled over channels), so one penalty treats them alike. Features and outcome are centered on the channel, so
  there is no intercept to penalize.
- **Penalty.** Ridge, with the strength chosen on a tuning slice: learn from each channel's oldest 60% of videos, check
  on the next 20%. Share of view differences explained, by penalty:

  | Penalty | 30 | 100 | 300 | **1,000** | 3,000 | 10,000 |
  |---|---|---|---|---|---|---|
  | Share explained | −0.7% | 13.0% | 19.8% | **20.4%** | 16.0% | 9.2% |

- **Why ridge.** About 100 features for 27 to 907 videos means unpenalized regression would chase noise. Ridge keeps
  every feature but shrinks all slopes.
- **Alternative tested: elastic net**, which can drop features entirely. Its tuned settings were alpha 1.0, lasso share
  0.1.
- **Time control.** Upload date stays in the model, because channels grow: on the middle channel newer videos averaged
  +36% more views. The alternative, leaving it unpenalized (Frisch-Waugh), was also tested.

## 5.4 Advice rule

For each channel, every suggestable feature is scored by its predicted change per step:

- one trait point;
- switching a yes/no trait;
- doubling the length;
- 10 more title characters.

A feature qualifies only if:

- it varies on the channel (at least 5 videos on either side of the median); and
- the step is still possible from the channel's typical (median) video. There's no "more" of a trait it already scores
  4 of 4 on, and no "less" of one at 0.

The three largest changes, by size, are the advice.

**Example.** For First We Feast, "challenge" and "taste test" have large positive slopes, but Hot Ones already scores 4 of
4 on both, so they aren't suggested.

![First We Feast: change in day-7 views per step for its 12 largest suggestable features. Red bars are the three suggestions.](figures/final_ridge_example.png)

## 5.5 Decision rule set before results

When two options differ by less than 4 points in how often the advice points the right way (pooled over both backtests,
section 6.2), take the simpler one. That meant the shared curve over per-channel curves, and ridge over elastic net. The
rule was written into `docs/MODELING_ASSUMPTIONS.md` before the final build.

## 5.6 What we tried before, and why we changed it

| Period | Approach | Why we moved on |
|---|---|---|
| Oct 15 | Plain OLS and lasso on all videos, random 80/20 split | Lasso's test R² of 0.66 was mostly channel identity: shuffling traits within channels lost almost nothing |
| Nov 4 to 19 | Three ways to control for video age (one curve, a curve per channel, views at a fixed age) | Curves 1 and 2 gave the same trait effects (r = 1.00); fixed ages had too few videos. Traits added only +0.4 points of within-channel R² |
| Nov 27 | Within-channel ridge across all channels, Shorts and long-form, with a dashboard of sliders | Drivers did not replicate on later-tagged videos; a shared model says little about any one channel |
| Dec 7 to 9 | One model per channel, top-3 advice, time-ordered tests; outcome switched to day-7 views | This report |

# 6. Verification and evaluation

## 6.1 Day-7 estimates

We took videos whose day 7 was recorded and that also have a snapshot 14, 21, 30 or 45 days later. We pretended only
the later snapshot existed, moved it back to day 7, and compared with the recorded value. Curves were refit without the
test videos (5 folds by video).

| Days later | Videos | Shared curve: typical error / bias | Per-channel curve | No growth (use the later value) |
|---|---|---|---|---|
| 14 | 395 | 6.0% / −0.1% | 4.0% / +0.2% | 7.3% / +9.5% |
| 21 | 331 | 8.8% / −0.7% | 5.9% / −0.2% | 10.7% / +13.6% |
| 30 | 246 | 11.3% / −1.0% | 7.3% / −0.6% | 13.3% / +17.2% |
| 45 | 96 | 12.1% / −0.8% | 7.9% / −0.2% | 16.9% / +21.0% |

The per-channel curve is more accurate, but the advice it leads to was the same within the tie rule (+2.0 points pooled),
so the shared curve stays.

**Limitation:** half of the estimates start from a snapshot past day 183, beyond what this test covers.

## 6.2 Time-ordered backtest

Each channel's videos are put in upload order. Every check refits every channel's model on the older part only, picks
its top 3 changes, and scores them on the newer part. Channels need at least 12 training and 5 test videos.

![Backtest design: grey = videos the model learns from, red = videos it is checked on.](figures/final_backtest_design.png)

- **Newest 20%:** learn from the oldest 80%, check on the newest 20%. This matches real use.
- **Three periods:** learn from the oldest 50%, 70% and 85%; check on the next 20%, 15% and 15%. One lucky stretch
  can't decide.
- **Pooled:** all checked suggestions from both, counted together. Three periods is three quarters of the pool, and its
  last period overlaps the newest 20%, so the pool holds less independent evidence than its count suggests.

A random split would have let the model learn from videos newer than the ones it is tested on. On an earlier snapshot it
explained 24% vs 16% for the time-ordered split, flattering the model by half.

## 6.3 Metrics

1. **Right direction** (the main metric). For each suggestion, among the channel's test videos, the correlation between
   the feature and log day-7 views must have the same sign as the advice. It is a hit or a miss per suggestion, counted
   for the top 3 only, since those are what the creator sees.
   - Its weakness: a near-zero correlation counts as a full hit.
   - The check uses a raw correlation, which is what a creator would see, rather than the model's partial effect, which
     would be too noisy on 5 to 30 test videos.
2. **Views gap.** Each test video gets a follow score: the sum, over the three suggestions, of the sign times the
   standardized distance from the test average. The gap is the average log views of the top half minus the bottom half.
   It puts size back into the evaluation.
3. **Share of view differences explained.** R² on the test videos after centering actual and predicted views on each
   channel's test average. This measures how well the model ranks new videos within a channel, ignoring any miss in
   overall level.
4. **Baseline.** Three random suggestable features with random signs, 10 draws, scored the same way.

![How right direction is scored, for First We Feast's newest-20% check: the model learned from the oldest 122 videos and suggested longer videos, more skit and more animation; among the 31 newest videos all three correlate the right way (skit only barely).](figures/final_right_direction_example.png)

## 6.4 Results

| | Newest 20% | Three periods | Pooled |
|---|---|---|---|
| Suggestions checked | 65 | 190 | 255 |
| Right direction | **64.6%** (42) | **57.4%** (109) | **59.2%** (151) |
| Random advice: average (range over 10 draws) | 50.2% (37.9-64.1%) | 49.7% (44.3-55.9%) | 49.8% (46.3-54.5%) |
| Views gap, middle channel | **+13.4%** | **+14.1%** | |
| Views gap, average channel (positive on) | +15.0% (17 of 23) | +15.6% (15 of 23) | |
| Random advice views gap | −2.8% | −1.2% | |
| Share explained, all test videos | 13.3% | 14.3% | |
| Share explained, middle channel | 3.3% | 3.0% | |

![Right direction by backtest, against three random changes.](figures/final_right_direction_results.png)

**Comparisons decided by the tie rule** (elastic net or per-channel curve minus the chosen option, points of right
direction):

| Alternative | Newest 20% | Three periods | Pooled | Decision |
|---|---|---|---|---|
| Elastic net instead of ridge | −1.5 | +3.4 | +2.2 | Tie: ridge (it also explains more: 13.3% vs 10.0%) |
| Per-channel growth curve | 0.0 | +2.6 | +2.0 | Tie: shared curve |
| Upload date unpenalized | −1.5 | +2.6 | +1.6 | Tie: penalized (explains more: 13.3% vs 12.3%; middle channel 3.3% vs −2.0%) |

## 6.5 Sensitivity and robustness

- **By training share.** Right direction was 69% when learning from 50% of each channel's timeline, 54% at 60%, 42% at
  70%, 65% at 80% and 59% at 85%. Random advice was about 49% at each. The advice is above chance overall, but not in
  every period: the 60% and 70% windows were at or below chance.
- **By suggestion rank** (three periods): 53% / 62% / 57% for the first, second and third suggestion. The ranking within
  the top 3 is not informative.
- **Most suggested features.** Doubling the length was suggested 35 times across the backtests and was right 69% of the
  time.
- **Earlier sensitivity runs** (December 6 snapshot, previous setup):
  - Any channel minimum from 15 to 60 videos gave the same accuracy (63-66%).
  - All step rules tied (62-66%).
  - The 4th and 5th suggestions were right much less often than the top 3.
- **Scale limit.** Before the "no more than 4 of 4" fix, right direction read 67% / 62%. Some of those hits were
  suggestions a creator couldn't follow, so the lower, fixed numbers are the honest ones.

## 6.6 Assumption 8: channels grow faster than a straight line

Each channel's newest 20% of videos came in **+47% above the model's prediction** (median channel, 20 of 23 channels
above zero). The effect is the same for recorded and estimated day-7 views, so it is real and not a curve artifact.
In-sample residuals are flat for the first 70% of each timeline and jump in the last 30%.

- **What it affects:** the predicted view level, not the advice.
- **How we handle it:** the app shows changes against the channel's typical video, never a forecast.
- **What we tested:** leaving the time control unpenalized cut the gap to +30% but tied on advice and explained less, so
  the simpler setup stayed.

## 6.7 Reproducibility checks

- **Frozen snapshot.** Every number comes from the December 9 snapshot (`FREEZE_DATE` in `build_dataset.py`).
- **Seeds.** Random draws use seed 585.
- **One notebook reproduces everything.** `notebooks/15_channel_advice.ipynb` runs end to end from the mart table with
  no manual steps; this report's numbers are its outputs.
- **Checked twice.** The build was run on the December 8 snapshot and again on December 9, with the same choices and
  similar numbers (right direction 67% / 61% before the scale-limit fix).

# 7. Findings and interpretation

1. **Advice from a channel's own past points the right way more often than chance: 6 in 10 vs 5 in 10.** For a creator
   deciding what to try next, that's a better-than-coin-flip starting point at almost no cost.
2. **The size of the gain is not established.** The views gap (+13% on the middle channel) is promising, but it compares
   videos that happened to follow the advice with those that didn't, which is not a controlled experiment. The features
   explain little of the variation (3% on the middle channel): most of what makes one video beat another (topic, timing,
   thumbnail, luck) is not in our data.
3. **Length is the most consistent lever.** It was suggested for 10 of 23 channels, almost always "longer", within the
   3-to-30-minute range we studied.
4. **Simpler choices held up.** A shared growth curve, ridge, and a penalized time control did as well as the more
   complex alternatives on the advice.
5. **Channels are on the rise.** The newest videos beat the trend on 20 of 23 channels, so any tool that forecasts views
   from a channel's history must anchor on its most recent videos.

**Mapping back to the stakeholder problem.** The creator asked "what should I change?" We can answer with a short,
specific, testable list grounded in their own numbers, and we are honest that it is a list of experiments.

# 8. Errors, limitations and failure modes

| Failure mode | Effect | Guard |
|---|---|---|
| Unmeasured confounders (topic, thumbnail, promotion) | A trait gets credit for something else | Advice framed as "worth trying"; pilot to measure causally |
| AI mis-tags a trait | Advice on Gemini's reading, not the real trait | Only trust and recalibrate traits suggested; "rough guide" note on recalibrate traits |
| Channel changes direction | Advice goes stale | Refit as new videos arrive; monitor right direction monthly |
| Fewer than 25 long-form videos | Too little to learn from | No advice shown |
| Suggesting a step that is impossible (already 4 of 4) | Advice can't be followed | Scale limit in `pick_advice` |
| Long-video extrapolation | "Double the length" past 30 minutes is outside the data | App caps the suggestion at 30 minutes |
| Missed nightly run | Day 7 not recorded; stale data | Day 7 needs snapshots at most 3 days apart; reruns are idempotent; add a missed-run alert |
| Results don't carry over to small creators | Wrong advice for the target market | Pilot should include small creators |

**When not to trust it:** channels near the 25-video minimum, a channel that recently changed format, and any reading of
the % sizes as forecasts.

**Errors we found and fixed along the way:**

- An unordered query made the October train/test split change on every run.
- sklearn's `LinearRegression` silently lost rank on unscaled features.
- A random split flattered the model by half.
- The advice suggested "more" of traits already at the maximum.

# 9. Operational controls

- **Permissions and security:**
  - One Google service account reads the sheet, writes BigQuery and calls Vertex AI.
  - Its key lives in `.env` locally and in GitHub Secrets for Actions, and is never committed. A full-history secrets
    audit was done before the repository went public.
  - The YouTube API key is restricted to the Data API.
- **Cost:**
  - Tagging: about $0.01 a video (~$132 for 13,680 videos, including the backfill).
  - BigQuery storage and queries: well inside the $300 course credit.
  - GitHub Actions: free on a public repository.
  - Tagging runs have a per-run dollar cap.
- **Latency:** a new video is ingested the night after upload and tagged the same night; its day 7 is recorded a week
  later. The app reads exported files, so it responds instantly.
- **Human review:**
  - The team owns the trait definitions and the channel list.
  - A change to the trait list blocks tagging until the hash is updated on purpose.
  - Model choices follow rules set before results.
- **Failure handling:** tagging retries on rate limits with jittered backoff and saves results as it goes, so a cancelled
  run loses nothing. Ingest reruns overwrite the same day.

# 10. Recommendation and adoption

| | |
|---|---|
| Action | Offer the tool to creators as "three changes worth trying", labeled as patterns from their own videos |
| Owner | The creator decides what to make; the team owns the pipeline, model and monitoring |
| How it's used | Before planning a video, pick one change; a week after upload, compare day-7 views with the last 10 videos (shown in the app) |
| Monitoring | Right-direction rate on each month's new videos (act if it drifts toward 50%); nightly job status; videos per day and tagging cost per day |
| Next step | 8-week pilot, 5 to 10 creators including small ones: alternate videos with and without one suggested change, compare day-7 views. That gives the first causal estimate of the gain |
| Improvements | Rewrite the 23 weak trait definitions and re-tag a sample; add likes and comments as outcomes; extend to Shorts |
| Expected impact | See section 1: hundreds to thousands of dollars a year for a mid-size creator if the gain is 2% to 13%, at ~$0.01 per video |

# 11. AI-assisted implementation

| | |
|---|---|
| What AI did | Gemini 3.1 Flash-Lite watched and scored 13,680 videos on 79 traits. Claude Code (Anthropic) wrote the ingestion, tagging, modeling and app code; ran the backtests; drafted charts, this report and the slides |
| What the team decided | The question and the promise; the channel list; the 79 trait definitions; day-7 views as the outcome; one model per channel; which features may be suggested; the tie rule and every other choice rule, before the results; when to stop adding complexity |
| Guardrails | Hand-tagged videos to check the AI's tags; shuffled-trait and random-advice baselines; time-ordered tests only; rules written down before the final build; every number reproduced from a frozen snapshot by one notebook; the team reviewed every result and asked for the explanations behind each choice |

# Appendix A. Reproducing the work

Repository: `github.com/Leotyang/youtube-engagement-insights`, branch `leotyang/model`.

```bash
# environment: Python 3.14 (conda base) with pandas, numpy, scikit-learn, google-cloud-bigquery,
# pyarrow, matplotlib, streamlit; a .env with GCP_PROJECT_ID and GOOGLE_APPLICATION_CREDENTIALS

python src/model/build_dataset.py --curve general      # mart table youtube.mart_long_form_videos + data/model CSV
jupyter nbconvert --to notebook --execute --inplace notebooks/15_channel_advice.ipynb   # every number above
python src/model/export_model.py                       # dashboard/model/channel_* files
python deck/make_figures.py                            # docs/figures/final_*.png
streamlit run dashboard/app.py                         # the app
```

| Setting | Value | Where |
|---|---|---|
| Freeze date | 2026-12-09 | `src/model/build_dataset.py` |
| Length window | 181 to 1,800 seconds | same |
| Minimum per channel | 25 videos | same |
| Day-7 bracket | snapshots at most 3 days apart | same |
| Dropped rare traits | prank, ASMR, haul | same |
| Ridge penalty grid | 30 to 30,000; chosen 1,000 | `src/model/channel_model.py` |
| Elastic-net grid | alpha 10^−2.5 to 10^1.5 (17 values) × lasso share 0.1 to 0.9 | same |
| Splits | tuning 60 to 80%; final 80 to 100%; periods 50 to 70, 70 to 85, 85 to 100% | same |
| Advice | top 3; at least 5 videos on either side of the median; scale limits 0-4 and 0-1 | same |
| Random baseline | 10 draws, seed 585 | same |

Further detail: `docs/MODELING_ASSUMPTIONS.md` (every setting, decision and assumption), `CLAUDE.md` (project log).

# Appendix B. Model card

| | |
|---|---|
| Model | 23 ridge regressions, one per channel, penalty 1,000 on standardized features |
| Intended use | Suggest three content changes worth trying in a channel's next long-form video |
| Not for | Forecasting view counts; Shorts; videos over 30 minutes; channels with fewer than 25 long-form videos; claims that a change causes more views |
| Training data | 3,594 long-form videos from 23 channels uploaded Oct 2025 to Dec 2026, frozen Dec 9, 2026 |
| Evaluation | Time-ordered backtests: right direction 64.6% (newest 20%) / 57.4% (three periods) vs ~50% random; views gap +13% / +14% (middle channel) |
| Known limits | Correlational; small effects (3% explained on the middle channel); AI-tagged features; large, hand-picked channels; channel growth not captured by a straight-line time trend |
