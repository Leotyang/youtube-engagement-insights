"""Backfill: tag every eligible video (not just each channel's newest MAX_VIDEOS_PER_CHANNEL) under one total budget.

Runs tag_videos.py repeatedly (each run stops at its own runtime limit) until the queue is empty or the estimated spend
since --since reaches --budget. Spend is read back from llm_tagged's token counts, so a crash or restart never loses
track of what was spent, and rerunning is safe: tagged videos drop out of the queue.

Usage: python src/backfill_tags.py --budget 85 --since 2026-11-27T00:00:00Z
"""
import argparse
import subprocess
import sys
import time
from datetime import datetime, timezone

from bigquery_io import get_bq_client, query_rows
from config import GCP_PROJECT_ID, BQ_DATASET, INPUT_PRICE_PER_M, OUTPUT_PRICE_PER_M

parser = argparse.ArgumentParser()
parser.add_argument("--budget", type=float, required=True, help="total USD for the whole backfill")
parser.add_argument("--since", required=True, help="UTC timestamp the backfill started; spend is counted from here")
parser.add_argument("--max-runs", type=int, default=30)
args = parser.parse_args()

bq_client = get_bq_client()


def spent_since():
    """Estimated USD of every tagging request since --since (one request's tokens appear on each of its rows)."""
    rows = query_rows(bq_client, f"""
        SELECT SUM(request_input_tokens) AS input_tokens, SUM(request_output_tokens) AS output_tokens
        FROM (SELECT DISTINCT request_id, request_input_tokens, request_output_tokens
              FROM `{GCP_PROJECT_ID}.{BQ_DATASET}.llm_tagged` WHERE tagged_at >= '{args.since}')""")
    row = rows[0]
    return (row.input_tokens or 0) / 1e6 * INPUT_PRICE_PER_M + (row.output_tokens or 0) / 1e6 * OUTPUT_PRICE_PER_M


for run in range(1, args.max_runs + 1):
    spent = spent_since()
    remaining = args.budget - spent
    print(f"[{datetime.now(timezone.utc):%Y-%m-%d %H:%M}Z] run {run}: spent ${spent:.2f} of ${args.budget:.2f}", flush=True)
    if remaining < 1:
        print("Budget reached; stopping.", flush=True)
        break
    result = subprocess.run([sys.executable, "src/tag_videos.py", "--env", "github", "--per-channel", "100000",
                             "--max-spend", f"{min(remaining, 25):.2f}"], capture_output=True, text=True)
    lines = (result.stdout + result.stderr).strip().splitlines()
    print("\n".join(line for line in lines if not line.startswith("Batch ")), flush=True)
    if any(line.startswith("This run: 0 videos") for line in lines):
        print("Queue empty; done.", flush=True)
        break
    if result.returncode != 0:
        print(f"tag_videos.py exited {result.returncode}; waiting 10 min before the next run", flush=True)
        time.sleep(600)
print(f"Final estimated spend since {args.since}: ${spent_since():.2f}", flush=True)
