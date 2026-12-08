"""Tag the hand-tagged videos with other Gemini models (same prompt and trait list as src/tag/tag_videos.py) and
compare each model with the human tags. Scores are cached in model_test_scores.json, so reruns only call
the API for missing (model, video) pairs.

Run: python analysis/human_vs_ai/model_test.py gemini-3.8-flash gemini-3.5-flash-lite ...
"""
import sys, os, re, json, time
import numpy as np, pandas as pd
from scipy.stats import spearmanr
from concurrent.futures import ThreadPoolExecutor

W = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(W, "..", ".."))
sys.path.insert(0, REPO + "/src")
sys.path.insert(0, REPO + "/src/youtube-ingest")
import config
from youtube_api import get_client, get_videos
from google import genai
from google.genai import types

# Reuse human_vs_llm.py's parsing of the Manual Tagging tab: it builds df_h (human) and df_l (production
# flash-lite tags) for the same videos. Only its top part runs (up to the per-trait comparison).
source = open(f"{W}/human_vs_llm.py").read()
exec(source[:source.index("diff = df_l - df_h")].replace("__file__", repr(f"{W}/human_vs_llm.py")))

# Same prompt text as production: pull the constants out of tag_videos.py instead of copying them.
tagger = open(f"{REPO}/src/tag/tag_videos.py").read()
exec(tagger[tagger.index("LINEAR_SCALE = "):tagger.index("traits = get_traits()")])
trait_lines = "\n".join(
    f"- {t['column']} [{'0/1' if t['scale'] == 'binary' else '0-4'}]: {t['definition']}" for t in traits)
trait_schema = {"type": "object",
                "properties": {t["column"]: {"type": "integer", "minimum": 0, "maximum": 1 if t["scale"] == "binary" else 4} for t in traits},
                "required": trait_cols}

meta = get_videos(get_client(), ids).set_index("id").to_dict("index")

PRICES = {  # USD per 1M tokens (input, output incl. thinking); Gemini API list prices as of 2026-11-27
    "gemini-3.1-flash-lite": (0.25, 1.50), "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.8-flash": (0.75, 3.75), "gemini-3.1-pro-preview": (2.00, 12.00)}
cache_path = f"{W}/model_test_scores.json"
cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
client = genai.Client(vertexai=True, project=config.GCP_PROJECT_ID, location=config.TAGGING_LOCATION,
                      http_options=types.HttpOptions(timeout=600_000))


def tag(model, vid):
    m = meta.get(vid, {})
    title = m.get("snippet.title", "")
    description = (m.get("snippet.description") or "")[:300]
    contents = [types.Part.from_text(text=f"Video ID: {vid}"),
                types.Part.from_uri(file_uri=f"https://www.youtube.com/watch?v={vid}", mime_type="video/mp4"),
                types.Part.from_text(text=PROMPT.format(n=1, linear_scale=LINEAR_SCALE, binary_scale=BINARY_SCALE, traits=trait_lines,
                                                        videos=f"- {vid}: \"{title}\" - {description}".replace("\n", " ")))]
    schema = {"type": "object", "properties": {vid: trait_schema}, "required": [vid]}
    for attempt in range(5):
        try:
            r = client.models.generate_content(model=model, contents=contents, config=types.GenerateContentConfig(
                response_mime_type="application/json", response_json_schema=schema))
            u = r.usage_metadata
            out = (u.candidates_token_count or 0) + (getattr(u, "thoughts_token_count", None) or 0)
            return vid, {"scores": json.loads(r.text)[vid], "input_tokens": u.prompt_token_count, "output_tokens": out}
        except Exception as error:
            print(f"  {model} {vid}: {type(error).__name__} {str(error)[:120]}; retry {attempt + 1}")
            time.sleep(15 * 2 ** attempt)
    return vid, None


for model in sys.argv[1:]:
    todo = [v for v in ids if v not in cache.get(model, {})]
    print(f"{model}: tagging {len(todo)} videos")
    with ThreadPoolExecutor(max_workers=4) as pool:
        for vid, result in pool.map(lambda v: tag(model, v), todo):
            if result:
                cache.setdefault(model, {})[vid] = result
                json.dump(cache, open(cache_path, "w"), indent=1)

lin = [t for t in trait_cols if scale_of[t] == "linear"]
models = {"gemini-3.1-flash-lite (production tags)": df_l}
for model, by_vid in cache.items():
    models[model] = pd.DataFrame({v: r["scores"] for v, r in by_vid.items()}).T.reindex(index=ids, columns=trait_cols).astype(float)
rows = []
for name, df_m in models.items():
    have = df_m.dropna(how="all").index
    diff = df_m.loc[have] - df_h.loc[have]
    per_video = [spearmanr(df_h.loc[v, lin], df_m.loc[v, lin])[0] for v in have]
    per_trait = [spearmanr(df_h.loc[have, t], df_m.loc[have, t])[0] for t in lin
                 if df_h.loc[have, t].nunique() > 1 and df_m.loc[have, t].nunique() > 1]
    row = {"model": name, "videos": len(have), "exact": (diff == 0).mean().mean(), "within_1": (diff.abs() <= 1).mean().mean(),
           "mae": diff.abs().mean().mean(), "bias": diff.mean().mean(),
           "rank_per_video": np.median(per_video), "rank_per_trait": np.nanmedian(per_trait)}
    key = name.split(" ")[0]
    if key in cache and key in PRICES:
        r = list(cache[key].values())
        price_in, price_out = PRICES[key]
        row["usd_per_video"] = np.mean([x["input_tokens"] * price_in / 1e6 + x["output_tokens"] * price_out / 1e6 for x in r])
        row["output_tokens_per_video"] = np.mean([x["output_tokens"] for x in r])
    rows.append(row)
df_compare = pd.DataFrame(rows).set_index("model")
print("all-zeros baseline exact:", round((df_h == 0).mean().mean(), 3))
print(df_compare.round(3).to_string())
df_compare.to_csv(f"{W}/model_test_summary.csv")
