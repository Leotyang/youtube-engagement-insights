# Which age control, which traits, which traits to drop (2026-11-19)

Data: BigQuery through the Nov 19 snapshot (Oct 15 one-time pull + continuous daily pull, 30 snapshot days, 410K rows,
~14.2K videos), 3,243 tagged videos with views and likes on 51 channels. Every result controls for metadata (duration,
Shorts, publish time, title and description length, tags, captions, paid placement) and channel.

| Notebook | What it does |
|---|---|
| `08_age_option1_universal_curve` | Option 1: one growth curve per metric (views, likes), channel-bootstrap band, evaluation v2 |
| `09_age_option2_curve_by_format_size` | Option 2: curve = 17 age pieces x [1, Shorts, log subscribers, Shorts x log subscribers] |
| `10_age_option3_fixed_age` | Option 3: views / likes at exactly day 1, 3, 5, 7, 14, 30, 60, 90 |
| `14_age_options_trait_signal` (was `11_...`) | All candidate targets on the same trait-signal yardsticks |
| `12_trait_importance` | Per-trait signal under the chosen target, three ways, plus per category |
| `13_trait_pruning` | Tag-quality checks per trait, keep / redefine / drop, refit without the dropped traits |

Shared code: `src/model/analysis_tools.py`. Numbers: `data/analysis/` (gitignored; rerun the notebooks in order 08, 09, 10, 14, 12, 13, after
`analysis/human_vs_ai/human_vs_llm.py`).

## 1. Which age option finds the strongest trait signal?

**Yardsticks.** (a) Trait gain: cross-validated R² with the 79 traits minus without, against the same traits shuffled
within channel (a real gain above the best shuffled gain is signal, not just extra columns). (b) Traits significant
one at a time (within-channel permutation test, Benjamini-Hochberg q < 0.10). Option 3 covers fewer videos, so all
options were also scored on exactly the videos each day-A target covers.

| Target | Videos | Views gain (pps) | Likes gain (pps) | Traits q < 0.10 (views / likes) |
|---|---|---|---|---|
| Option 1: one curve | 3,243 | +0.36 (shuffled best −0.49) | +0.84 (−0.60) | 18 / 29 |
| Option 2: curve by format x size | 3,243 | +0.36 (−0.72) | +0.84 (−0.54) | 15 / 29 |
| Option 3: day 3 | 958 | −1.20 (−2.19) | +0.04 (−2.36) | 2 / 23 |
| Option 3: day 7 | 961 | −2.11 (−2.18) | −0.98 (−2.22) | 3 / 17 |
| Option 3: day 30 | 810 | −0.75 (−2.00) | +0.40 (−2.07) | 17 / 14 |

- **Real traits beat shuffled traits under every target**, so the traits carry signal however age is handled.
- **On the same videos, the target barely matters.** Options 1, 2 and day A differ by ≤ 0.6 pps; early days (1, 3)
  are slightly ahead of options 1/2 on views. **Sample size is what matters**: with ~950 videos, 79 traits lower CV R²
  for every target (the traits still beat shuffled ones, but ridge can't learn 79 effects from 950 videos).
- **Options 1 and 2 are interchangeable**: same projection error (14 days ahead, within 1.5 points at every start age),
  same trait gain, identical trait ranking (r = 1.00). Letting the curve vary by format and channel size does not
  improve projections.
- **Option 3's appeal for creators holds up**: a video's rank within its channel at day 1 agrees 0.90 (Spearman) with
  its rank at day 14, day 3 agrees 0.96, day 7 agrees 0.99. Early views already tell you how a video will stand.
- **Trait rankings agree moderately across targets**: option 1 vs day 3/7/14/30 = 0.65-0.75; neighbouring days agree
  0.85-0.97; day 1 and day 60 are the outliers (0.5).

**Choice: option 1** for trait importance (simplest, all 3,243 videos, most power). Revisit a day-3 target when it
covers ~3,000 tagged videos (about 2 more months of the daily log at ~30 tagged uploads a day).

## 2. Which traits show the strongest signal? (option 1)

"Strong" = q < 0.10 one at a time, same sign in ≥ 90% of 20 ridge refits with all traits together, and most channels
agree on the direction. Effects are % change in views (likes) per trait point (0-4 scale), within channel.

| Trait | Views | Likes | Note |
|---|---|---|---|
| Suspense / cliffhanger | **+16%** | **+15%** | strongest and most consistent (80% of channels agree) |
| Curiosity-gap hook | **+17%** | **+17%** | AI scores it > 0 on 96% of videos; the level varies |
| Visual dependency | **+15%** | **+19%** | |
| Documentary / investigation | **+11%** | +13% | |
| Storytelling, emotional, education/science, news & politics, explainer, editing pace | | **+8 to +15%** | likes only |
| Promotional | **−10%** | **−12%** | |
| Commentary | **−8%** | **−10%** | |
| Podcast / long-form conversation | **−8%** | **−18%** | |
| Relatability | **−8%** | −8% | |
| News / update | **−7%** | **−9%** | |
| Face on camera | **−7%** | −9% | |

13 strong traits for views, 17 for likes (`trait_importance_views.csv`, `..._likes.csv`). Per category (CV R² gain from
that category alone): Audience Hooks +0.40 / +0.48 pps (views / likes), Tone and Emotion +0.35 / +0.35, Format
+0.20 / +0.57, Production +0.12 / +0.26, Subject Matter −0.10 / +0.06 (no signal beyond channel: a channel's topic is
already in the channel dummies).

**How big is this?** All 79 traits explain ~1.6% of the views variance and ~3.7% of the likes variance left after
metadata and channel. Channel identity explains ~70% of log views. The traits are real but small drivers next to who
the creator is; likes respond to content more than views do.

## 3. Which traits to let go

Quality checks (signal not used, to avoid circularity): humans vs AI on 23 hand-tagged videos ('drop or redefine'
triage), AI vs itself on 100 re-tagged videos (weighted kappa in the bottom quartile, ≤ 0.83), rarity (> 0 on under 5%
of videos). Vague = fails ≥ 2 (10 traits).

- **Drop (5): prank, compilation, collaboration / guest feature, high energy, on-screen text / captions.** Vague and no
  signal for views or likes.
- **Redefine (14): curiosity-gap hook, relatability, community callbacks, livestream highlights, haul / shopping,
  call to action, promotional, face on camera, experiment, true crime, music / sound design, editing pace, visual
  dependency, suspense / cliffhanger.** They fail a quality check yet carry a signal, and they include the strongest
  traits. The concept seems to matter; the definition doesn't reach humans and the AI the same way. The effect we
  measure is "Gemini's reading of the trait", so tighten these definitions before presenting them as creator advice.
- **Keep (60).**

Refit (CV R² gain from the traits, pps; traits at q < 0.10):

| Trait set | Views | Likes |
|---|---|---|
| All 79 | +0.36 (18) | +0.84 (29) |
| Without the 5 recommended drops | **+0.38 (20)** | **+0.87 (29)** |
| Without the 10 vague | +0.31 (14) | +0.81 (24) |
| Without all 25 'drop or redefine' | +0.20 (9) | +0.64 (18) |
| Dropping 10 at random (10th-90th pct) | +0.20 to +0.44 | +0.68 to +0.90 |

Dropping the 5 adds a little signal and loses nothing; dropping the 10 or 25 throws signal away. Gains of this size
are inside the random-drop range, so the honest claim is "pruning the 5 costs nothing and simplifies the trait list",
not "pruning improves the model". Ridge coefficient sign stability is unchanged (~0.90).

## Caveats

- Observational, within channel: traits are associated with views, not shown to cause them (topic trends and a
  creator's style changes over time remain).
- Correlated traits share credit: one-at-a-time effects count shared signal for each trait; the ridge column splits it.
- Human-vs-AI quality rests on 23 hand-tagged videos; more hand tags (class form) would sharpen the drop / redefine
  split.
- Both growth curves over-correct old videos (within-channel slope on log age: raw +0.04, normalized −0.11): the curve
  fits mean growth, which fast growers pull up. A median-based curve is still open.
