# Modeling setup and assumptions

What the final model does, what it takes for granted, and what we have and haven't checked. Update this file whenever
one of these changes. Last updated: 2026-12-07.

**Status:** the test results below come from exploratory scripts on the Dec 6, 2026 snapshot. The main notebook isn't
built yet; it has to reproduce these numbers before they go in the report.

## 1. What we promise

> Based on your own past videos, these are the changes most worth trying in your next one.

- **Who it's for:** creators with enough tagged long-form videos of their own. The limit is their number of videos, not
  their subscriber count.
- **What it isn't:** a promise that a change *will* increase views, or by how much (section 6).

## 2. Which videos we use

| Choice | Setting | Why |
|---|---|---|
| Format | Long-form only: over 3 minutes, up to about 30 | For Shorts, no model predicted a channel's newest videos well. Videos over 30 minutes were never tagged (cost) |
| Age | At least 14 days old at the snapshot | Views grow about 1% a day by day 14 and 0.3% by day 30 (notebook 08) |
| Channel size | At least 25 such videos | The smallest size we tested. 23 of 49 channels qualify, with 3,497 videos (26 to 883 each, median 67) |
| Outcome | log(total views) at the snapshot | Views are very uneven. On the log scale, effects are percentages and one viral video can't dominate |

## 3. The model

**One ridge regression per channel:**

    log(views) = starting point + slope × each feature + slope × log(age)

- **Features (89):** 75 AI-scored traits, video length, title length, number of tags, captions, paid placement, upload
  time of day and weekday. Four of the 79 traits are left out: three are too rare (prank, ASMR, haul) and one nearly
  duplicates food and cooking (taste test).
- **Raw scores go in.** Subtracting the channel's average first would give exactly the same slopes, because each channel
  has its own starting point. (It would matter in a model shared across channels, where it is called fixed effects.)
- **Controlling for the channel:** each creator is only compared with themselves, so channel size and usual style can't
  be mistaken for the effect of a trait.
- **Common scale:** before fitting, each feature is divided by its typical spread within a channel (one number per
  feature, the same for every channel), so the penalty treats them alike.
- **Ridge penalty:** minimizes prediction error + penalty × (sum of squared slopes). A slope stays large only if it helps
  predict enough videos, so patterns resting on one or two videos shrink to almost nothing. The starting point isn't
  penalized.
- **Penalty strength:** 300 for every channel, chosen by fitting on the oldest 60% of each channel's videos and checking
  the next 20%. Channels with fewer videos automatically get more cautious slopes.

*Example (The B1M, 64 older videos):* music / performance appears in 1 video. Looked at alone it seems to add 58% views;
after ridge, 1%. Travel / exploration appears in 17 videos: 44% alone, 13% after ridge.

## 4. How the advice is picked

1. Turn each slope into a % change in views for a realistic step: 2 points on a 0-4 trait, yes/no on a binary trait,
   double the length, 10 more title characters. Formula: e^(slope × step) − 1.
2. Keep only what a creator can change: traits other than subject matter, plus video length and title length (62).
3. Drop the 21 traits where humans and the AI disagree too much ("drop or redefine"), leaving 41.
4. Drop features that barely varied on that channel (fewer than 5 videos on either side of its median).
5. Suggest the 3 largest, up or down.

## 5. Assumptions

| # | We assume | If it's wrong | Checked? |
|---|---|---|---|
| 1 | Past patterns on a channel continue | Advice goes stale | **Yes, partly true:** section 6 |
| 2 | Nothing we don't measure moves together with a trait (topic, thumbnail, title wording, promotion) | A trait gets credit for something else | **No.** Our data can't settle it; it needs an experiment |
| 3 | The AI's score reflects the real trait | We advise on "Gemini's reading" of it | **Partly:** 63% exact match with humans on 23 videos. The worst 21 traits are never suggested |
| 4 | Each point on the 0-4 scale counts the same (0 to 1 = 3 to 4) | Steps are over- or understated | **Partly:** treating scores as a number worked best in notebook 06 (all formats, shared model) |
| 5 | Each trait works independently of the others | We miss combinations | **Partly:** a model that allows combinations didn't predict long-form views better (notebook 11, 993 videos) |
| 6 | Effects are percentages, the same for a channel's big and small videos | Sizes are off | No |
| 7 | Views have mostly settled by day 14, and log(age) covers the rest | Older videos look better than they are | **Yes, for how age is handled:** normalizing views with the growth curve gives nearly the same advice (section 7) |
| 8 | The channel itself was stable over the year | Growth looks like a trait effect. Age only partly covers this: with one snapshot, "older" and "published earlier" are the same thing | No |
| 9 | One penalty strength suits every channel | Some channels get too much or too little caution | No |
| 10 | Our channels resemble other creators | Results don't carry over | **No:** the team picked the channels, and their median is 4.9M subscribers |

**Built-in limit:** if a trait never changes on a channel, the model can't learn anything about it. We can only learn from
what a creator has already tried.

## 6. How we tested it

Every test is a **backtest**: learn from a channel's older videos, check on its newer ones.

**Does the advice point the right way?** Three suggestions per channel, picked from older videos. "Right" means newer
videos with more of the feature got more views (or fewer, if the advice was "do less"). A barely visible link counts.

| | Newest 20% of videos | Repeated over three time periods |
|---|---|---|
| Our suggestions right | **63%** (39 of 62) | **63%** (113 of 179) |
| Random suggestions right | 49% | 51% |
| Views of newer videos that matched the advice more vs less: average channel | +17% (90% range +2% to +37%) | +9% (−6% to +26%) |
| Same, middle channel | +6% | about 0% |

Two channels (triple j and Taylor Bell) pull the +17% up; without them it is +7%.

- **We can say:** the advice points the right way more often than chance, and that held when repeated.
- **We can't say:** how many extra views it brings, or that it works for every creator (the gap was positive in 13 of 22
  channels).

Caution: these are the same newest videos we used to compare models below, so the results may be slightly optimistic.

## 7. Alternatives considered

Share of the view differences among a channel's newest 20% of videos that each model explained (0% = no better than
guessing the channel's average):

| Model | Long-form (23 channels) | Shorts (36 channels) |
|---|---|---|
| One model shared by every channel | 10% | 0% |
| Shared model, adjusted per channel | 14% | 1% |
| **Separate model per channel (chosen)** | **16%** | 2% |

- **Why separate:** it fits the promise, is the simplest to explain, and did at least as well. The gap to the adjusted
  model is small, and on the advice test separate and shared models roughly tie.
- **Why not "all creators":** on channels it had never seen, the shared model did no better than guessing their average.
- **Why not a general list of drivers (notebook 11):** of the 20 long-form drivers found on the first ~3,500 tagged videos,
  only 5 clearly held up on the videos tagged later.
- **Why not normalize every video's views to the same day (e.g. day 7 or day 30) with the growth curve from notebook 08:**
  - It adds almost no data. Every video at least 14 days old is already in the model, whatever its age. Normalizing could
    only add the 119 younger videos in our 23 channels (about 3% more).
  - The target day can't matter. Changing it multiplies every video's views by the same number, which moves the starting
    point and no slope. Days 3, 7 and 30 gave identical suggestions.
  - Normalizing instead of putting log(age) in the model is a tie: 65% vs 63% of suggestions right, in both backtests, and
    56 of 62 suggestions are the same. We keep log(age) because it is simpler.

## 8. Still to decide

- The rule for "not enough evidence". Ridge always produces a top 3, even when the evidence is thin.
- Whether the dashboard shows sizes ("+13%"). Proposed: no, only direction, confidence and the creator's own examples.
- Whether 25 videos is the right minimum.
