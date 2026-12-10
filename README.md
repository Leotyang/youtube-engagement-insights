# YouTube Engagement Insight Tool

A data pipeline and modeling toolkit for measuring which content traits go with engagement on YouTube.
Every night it pulls channel and video data for a curated list of creators from the YouTube Data API into
BigQuery, and an LLM (Gemini on Vertex AI) watches new videos and scores each one on 79 content traits
(format, tone, production, audience hooks, subject matter). Regularized regression on those scores
estimates which traits are associated with views and likes. The goal is a per-creator dashboard where a
creator moves a slider per trait and sees the predicted effect; that part is planned.

Built for independent creators who don't have an analytics team. It started as a team project for USC's
DSO 585 (Data-Driven Consulting); background and research questions are in [docs/PROPOSAL.md](docs/PROPOSAL.md).

> Results describe associations in observational data, not causal effects.

<!-- TODO: credits (team members and roles, once teammates confirm they're fine being named) -->

## Status

Final deliverables done 2026-12-10: report ([docs/FINAL_REPORT.md](docs/FINAL_REPORT.md)), deck, and the per-channel
advice app. Headline: on each channel's newest 20% of videos, the top-3 advice pointed the right way 65% of the time
(random changes: 50%). As of 2026-11-27:

| | |
|---|---|
| **Working** | Nightly ingest of channels, videos and daily engagement snapshots into BigQuery (GitHub Actions) |
| | Nightly LLM tagging of new videos on 79 traits, with spend and runtime caps; a one-off backfill (`src/tag/backfill_tags.py`) tags every video of 30 minutes or less |
| | Creator drivers (`notebooks/11_creator_drivers.ipynb`): which controllable features go with more views and likes, compared within each channel |
| | Dashboard prototype (`dashboard/app.py`): a slider per feature and the predicted change for a chosen creator |
| **In progress** | Refit on the fully tagged dataset (~13,000 videos) once the backfill finishes |
| **Planned** | Hosted dashboard (Streamlit Community Cloud) |
| | Audience-segment models |

## How it works

```mermaid
flowchart LR
    sheet["Google Sheet<br/>creator list + trait list"]
    yt["YouTube Data API v3"]
    gemini["Gemini 3.1 Flash-Lite<br/>on Vertex AI"]
    subgraph gha["GitHub Actions (nightly)"]
        ingest["src/youtube-ingest/ingest.py<br/>09:00 UTC"]
        tag["src/tag/tag_videos.py<br/>10:00 UTC"]
    end
    subgraph bq["BigQuery: dataset youtube"]
        core[("channels<br/>videos")]
        snaps[("video_daily_snapshots<br/>channel_daily_snapshots")]
        tagged[("llm_tagged")]
    end
    nb["notebooks/<br/>EDA, OLS, Lasso (5-fold CV)"]
    sent["Sentiment features<br/>(planned)"]
    dash["Per-creator dashboard<br/>trait sliders (planned)"]

    sheet --> ingest
    yt --> ingest
    ingest --> core
    ingest --> snaps
    sheet --> tag
    core --> tag
    tag -- "video URL + trait list" --> gemini
    gemini -- "79 scores per video" --> tag
    tag --> tagged
    core --> nb
    tagged --> nb
    nb -.-> dash
    sent -.-> dash

    classDef planned stroke-dasharray: 5 5
    class sent,dash planned
```

| Stage | Code | What it does |
|---|---|---|
| Creator and trait lists | [`src/sheet.py`](src/sheet.py), [`src/traits.py`](src/traits.py) | Read the team [Google Sheet](https://docs.google.com/spreadsheets/d/1TK60Al7OyGIbhZMVXZcjNbQjI0UmEqHp/edit?usp=sharing&ouid=101825006116878587105&rtpof=true&sd=true): which channels to track, and each trait's category, scale (0-4 or 0/1) and definition |
| Ingest | [`src/youtube-ingest/ingest.py`](src/youtube-ingest/ingest.py), [`src/youtube-ingest/youtube_api.py`](src/youtube-ingest/youtube_api.py) | For every channel on the sheet: upsert channel and video metadata, add new uploads from the past 365 days, re-fetch every video's counts, and write one snapshot row per video and per channel per day |
| Storage | [`src/bigquery_io.py`](src/bigquery_io.py) | Typed loads, upserts, and date-partitioned snapshot tables whose daily partition is overwritten, so rerunning a day is safe |
| Tagging | [`src/tag/tag_videos.py`](src/tag/tag_videos.py) | Gemini watches each video from its public URL and returns one integer per trait, enforced by a JSON schema. Queue: each channel's 50 newest videos of 30 minutes or less, round-robin across channels. Parallel requests with jittered retries; stops before the per-run spend cap |
| Human tagging | [`apps_script/build_tagging_form.gs`](apps_script/build_tagging_form.gs) | Builds a Google Form from the trait list (one 0-4 or 0/1 question per trait, all starting at 0). Each submission adds a column to the sheet's Manual Tagging tab, the human baseline the AI tags are compared against |
| Modeling | [`notebooks/`](notebooks) | One-hot trait encoding plus YouTube metadata and tag features; OLS baseline, then Lasso with the penalty chosen by 5-fold CV on the training split and a held-out 20% test set |

## Automated workflows

Two GitHub Actions workflows run the pipeline. Both run on a schedule from `main` and can be started by
hand (Actions tab → workflow → **Run workflow**). They authenticate with the repository secrets
`GOOGLE_SERVICE_ACCOUNT_JSON` and `YOUTUBE_API_KEY`.

| | [Ingest videos](.github/workflows/ingest_videos.yml) | [Tag videos](.github/workflows/tag_videos.yml) |
|---|---|---|
| **When** | Daily 09:00 UTC | Daily 10:00 UTC, an hour after ingest |
| **Runs** | `python src/youtube-ingest/ingest.py --env github` | `python src/tag/tag_videos.py --env github` |
| **Does** | Reads the creator list from the sheet; for those channels, upserts `channels` and `videos` (new uploads included) and writes today's partition of `video_daily_snapshots` and `channel_daily_snapshots`. Never deletes anything | Builds the queue of untagged eligible videos from the sheet's channels and scores them with Gemini; appends the scores to `llm_tagged` in batches |
| **Stops early** | Fails if the sheet has no usable channel URLs | Before the per-run spend cap ($25), near 300 minutes, or after 3 failed batches in a row; the next run resumes the queue |
| **Rerun** | Safe: overwrites today's snapshot partition | Safe: already-tagged videos are skipped |
| **Manual inputs** | None | `max_videos` (tag at most N), `dry_run` (print the queue and estimated cost only) |

Checking logs and troubleshooting failed runs: [GIT_WORKFLOW.md § 8](GIT_WORKFLOW.md#8-github-actions-checking-runs-and-troubleshooting).

## Using the dashboard

```bash
pip install -r requirements-notebooks.txt streamlit
streamlit run dashboard/app.py
```

1. Pick a channel in the sidebar (First We Feast is the default). The top row shows the day-7 views of the channel's
   typical video and of its last 10 videos, and its typical length.
2. **3 things to try**: the three changes with the largest gain per step on that channel's own videos (one trait
   point, switching a yes/no trait, or doubling the length). Subject matter (the creator's niche), unreliably tagged
   traits, and traits already at the end of their 0-4 scale are never suggested.
3. **Try it**: sliders for the three changes; the estimate is the change against the typical video, not a forecast.
4. **How sure we are**: how often advice like this held up on each channel's newer videos in the backtest.

The app reads `dashboard/model/channel_*` (written by `src/model/export_model.py`); it never queries BigQuery.
Suggestions are patterns in past videos, not guaranteed results.

![Dashboard](docs/figures/final_dashboard.png)

## Data

| | As of 2026-10-22 |
|---|---|
| Channels | 52, from the team sheet (curated across genres and sizes) |
| Videos | 13,216, published since 2025-10-15 (365-day window) |
| Traits | 79 in 5 categories: Format 33, Subject Matter 15, Tone and Emotion 11, Production 10, Audience Hooks 10. 75 scored 0-4, 4 binary |
| Tagged videos | 2,462 |
| Daily snapshots | Since 2026-10-15 (one row per video and per channel per day) |

**What's collected:** every field the YouTube Data API returns to an API key (title, description, tags,
category, duration, publish time, lifetime views, likes, comments, …), plus channel subscribers and totals.
Engagement counts are lifetime totals, so the daily snapshots are what make growth over time measurable.

**BigQuery tables** (dataset `youtube`): `channels`, `videos` (one row per video, latest values),
`video_daily_snapshots`, `channel_daily_snapshots` (date-partitioned), `llm_tagged` (one row per video,
one column per trait).

## Results so far

From a frozen sample of 726 videos tagged by 2026-10-15 (random 80/20 split; the channel list has changed
since, and the notebooks are being updated):

| Target | Model | Train R² | Test R² |
|---|---|---|---|
| log(views) | OLS, 372 columns | 0.89 | 0.19 |
| log(views) | Lasso (keeps 118 columns) | 0.76 | 0.66 |
| log(likes) | OLS | 0.89 | 0.14 |
| log(likes) | Lasso (keeps 125 columns) | 0.76 | 0.64 |

Plain OLS overfits (372 columns for 580 training videos); Lasso generalizes. Raw view and like counts
are dominated by a few viral videos and don't predict well on either model, so the log targets are used.

AI vs human tags, on the 5 hand-tagged videos also in the dataset: 64% exact agreement and 86% within one
point on the 0-4 scale (mean absolute difference 0.55); present/absent F1 0.76. Five videos is a small
sample.

## Setup and running

**Prerequisites**
- Python 3.12
- A Google Cloud project with these APIs enabled: YouTube Data API v3, BigQuery, Google Sheets, Vertex AI
- A service account with BigQuery Data Editor, BigQuery Job User and Vertex AI User (Agent Platform User);
  share the Google Sheet with its email
- A YouTube Data API key

**Credentials:** create a `.env` file in the repo root (it is gitignored) with these variables:

| Variable | Value |
|---|---|
| `YOUTUBE_API_KEY` | Your YouTube Data API key |
| `GOOGLE_APPLICATION_CREDENTIALS` | Path to the service-account JSON key (keep the key file outside the repo) |

GitHub Actions uses the repository secrets `YOUTUBE_API_KEY` and `GOOGLE_SERVICE_ACCOUNT_JSON` instead.
Sheet, project, dataset, tagging model and budget settings are in [`src/config.py`](src/config.py).

**Install** (any Python environment works; Leo uses conda base instead of a `.venv`)
```bash
pip install -r requirements.txt              # pipeline
pip install -r requirements-notebooks.txt    # also for the notebooks
```
`GOOGLE_APPLICATION_CREDENTIALS` in `.env` must be this computer's absolute path to the key (a `.env` copied from
a Mac keeps `/Users/...`). Restart the notebook kernel after changing `.env`.

**Run**
```bash
python src/youtube-ingest/ingest.py --env local             # pull everything into BigQuery (+ CSV copies in data/)
python src/tag/tag_videos.py --dry-run           # show the tagging queue and estimated cost, no API calls
python src/tag/tag_videos.py --max-videos 3      # tag a few videos as a test
python src/tag/tag_videos.py                     # tag the queue (stops at the per-run spend cap)
jupyter notebook notebooks/                  # EDA and models (TODO: being updated to the current pipeline)
```
`--env github` writes BigQuery only (the scheduled runs use it).

Model and app (frozen on the 2026-12-09 snapshot):

```bash
python src/model/build_dataset.py --curve general   # mart table youtube.mart_long_form_videos
jupyter nbconvert --execute --to notebook --inplace notebooks/15_channel_advice.ipynb   # backtests
python src/model/export_model.py                    # dashboard/model/channel_*
python deck/make_figures.py                         # deck and report charts
```

Final report: [docs/FINAL_REPORT.md](docs/FINAL_REPORT.md). Model setup and decisions: [docs/MODELING_ASSUMPTIONS.md](docs/MODELING_ASSUMPTIONS.md).

## Repo structure

```
.github/workflows/   ingest_videos.yml (09:00 UTC), tag_videos.yml (10:00 UTC)
src/
  config.py          hand-maintained settings: sheet, BigQuery, scope, model, budget
  bigquery_io.py     BigQuery reads, writes, snapshot tables
  sheet.py           creator list from the Google Sheet
  traits.py          trait list from the Google Sheet
  youtube-ingest/    daily metrics from the YouTube API
    ingest.py        nightly ingest and daily snapshots
    youtube_api.py   YouTube Data API wrappers
  tag/               trait tagging with Gemini on Vertex AI
    tag_videos.py    tags the queue (--per-channel / --max-spend for backfills)
    backfill_tags.py repeats tag_videos.py under one total budget
  model/             modeling code
    build_dataset.py   mart table: one row per long-form video, day-7 views + 105 features
    growth_curve.py    growth curve that estimates day-7 views for videos first seen later
    channel_model.py   per-channel ridge, time-ordered backtests, top-3 advice
    export_model.py    writes dashboard/model/channel_*
    analysis_tools.py  helpers for the experiment notebooks
notebooks/           experiments and proof only: 00 EDA, 01 OLS baseline, 02 Lasso, 03 AI vs manual tags, 04-06 professor-meeting analysis,
                     07 age options as presented (2026-11-12), 08 universal growth curve, 11 creator drivers (exports the
                     dashboard model)
                     15 channel advice (final model: backtests and proof)
dashboard/           app.py (Streamlit, per-channel advice) and model/ (exported model files); app_notebook11.py is the old prototype
deck/                build_final_deck.py (final Google Slides deck), make_figures.py (charts), slides_api.py
apps_script/         build_tagging_form.gs: Google Form for human trait tagging, synced to the sheet
docs/                FINAL_REPORT.md, MODELING_ASSUMPTIONS.md, PROPOSAL.md (original proposal), figures/
TODO.md              task list and open questions
```

## Contributing

- New to the repo or to Git? Read [GIT_WORKFLOW.md](GIT_WORKFLOW.md): branches, pull requests, setup, and
  how to check and troubleshoot the GitHub Actions runs.
- Using Claude Code? [CLAUDE.md](CLAUDE.md) holds the project context and a running status log.
- Open tasks and questions are in [TODO.md](TODO.md).
