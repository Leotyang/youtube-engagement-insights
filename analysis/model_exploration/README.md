# Model exploration scripts (2026-12-07 to 12-09)

Throwaway scripts behind the numbers in `docs/MODELING_ASSUMPTIONS.md` ("Evidence so far"). Kept as a reference for how
each test was defined, not as production code: they `exec` cells from `notebooks/11_creator_drivers.ipynb` and use the
**old setup** (total views on the 2026-12-06 snapshot, log(age) as a control). The final model is rebuilt cleanly in
`src/model/` on day-7 views.

Run from `notebooks/` (they read notebook 11 and `../dashboard/model/effects.csv` by relative path):

    cd notebooks
    python ../analysis/model_exploration/withenv.py ../analysis/model_exploration/advice.py

`withenv.py` loads the repo's `.env` (BigQuery credentials) and then runs the script. Outputs from notebook 11's setup
cell go to `data/model_exploration/` (gitignored).

| Script | What it tests | Key result (old setup) |
|---|---|---|
| `pooling.py` | Shared vs per-channel vs shared + per-channel adjustment, on each channel's newest 20% and on unseen channels. Also the shared setup that the other scripts reuse | Long-form: separate 16%, adjusted 14%, shared 10% explained; unseen channels ~0% |
| `pooling2.py` | The same designs over a grid of per-channel penalties, newest 20% vs a random 20% | Penalty grid for the separate models |
| `holdup.py` | Do notebook 11's drivers replicate on videos tagged later? | 5 of 16 (Shorts), 5 of 20 (long-form) held up |
| `advice.py` | The top-3 advice backtest: right direction, views gap, random baseline, permutation check | 63% right (newest 20% and three periods) vs ~50% random |
| `sens.py` | Sensitivity: penalty, channel minimum, number of suggestions, "must vary" rule, size cutoff, age cutoff, step spreads | Penalty 300 best on the tuning slice; minimum 15-60 all 63-66% right; suggestions 4-5 right less often |
| `sens2.py` | Size cutoff for "not enough evidence"; equal-spread steps | <5% suggestions right 50-51% with +2-point steps |
| `sens3.py` | Step rules: +2 points vs +1 point (chosen) vs equal spread | 62-66% right for all three: a tie |
| `timecheck.py` | Time-ordered vs random split; leftover correlation between consecutive uploads; newest vs older views | Random split 24% vs time split 16% explained; advice 63% vs 62% |

The normalization test (growth curve vs log(age), 65% vs 63% right) was run inline and isn't saved here.
