"""Recolor the live deck's feature slide into actionable / abstract / fixed, in place.

The live deck has been re-created with new ids and edited by hand, so this finds the slide by its title and changes only
the feature boxes, the title, subtitle and footnote, and the speaker notes. Boxes are matched to features in the order
deck/build_final_deck.py drew them, and each box's text is checked against the feature's short label before anything
is sent.

    python deck/update_feature_slide.py
"""
import os
import sys

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from build_final_deck import BODY, DARK, DECK, PINK, RED, SHORT, WHITE, rgb, set_notes, slides

FEATURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dashboard", "model", "channel_features.csv")
GROUP_ORDER = ["Format", "Subject Matter", "Tone and Emotion", "Production", "Audience Hooks", "Length and text", "Time control",
               "Flags", "Upload time", "YouTube category"]
OLD_TITLES = ["105 features per video: what we can suggest", "105 features: what a creator can change"]
TITLE = "105 features: what a creator can change"
SUBTITLE = "Red = can change (64).  Pink = changeable but vague, hard to tag (12).  White = fixed, a control only (29)"
NOTE = ("★ = concrete, but the AI tagged it unreliably. Fixed: subject and genre (the niche), upload date (the channel's growth trend) "
        "and legal labels. Advice today picks from 42: the reliably tagged traits plus length and title length. 76 of the 79 traits "
        "are used: prank, ASMR and haul appear in about 1% of videos.")
NOTES = ("Every video is described by 105 features. 76 traits come from Gemini watching the video, scored 0 to 4 or yes or no; 29 come "
         "from the YouTube API. Red ones a creator can change on the next video: format, production, hooks, tone, length, upload time. "
         "Pink ones can change in principle but are a judgment call, like relatability or production quality: hard to define, hard to "
         "tag, and 'be more relatable' isn't a plan. White ones are fixed: the creator's niche, the channel's growth over time, and "
         "legal labels like made for kids. A star means the trait is concrete but Gemini disagreed with our hand tags. Advice today "
         "picks from the 42 reliably tagged ones. Every feature stays in the model so the others don't take its credit.")


def short(label):
    label = SHORT.get(label, label).split(" / ")[0].replace(" & ", ", ")
    for prefix in ["Category: ", "Upload on "]:
        label = label.replace(prefix, "")
    return label[:3] if label in ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] else label


def text_of(element):
    return "".join(run.get("textRun", {}).get("content", "") for run in element.get("shape", {}).get("text", {}).get("textElements", [])).strip()


def replace_text(oid, new_text):
    return [{"deleteText": {"objectId": oid, "textRange": {"type": "ALL"}}}, {"insertText": {"objectId": oid, "text": new_text}}]


df_features = pd.read_csv(FEATURES)
df_features["order"] = df_features["group"].map(GROUP_ORDER.index)
df_features = df_features.sort_values("order", kind="stable")

presentation = slides.get(presentationId=DECK).execute()
the_slide = next(s for s in presentation["slides"] if any(text_of(e) in OLD_TITLES for e in s.get("pageElements", [])))
elements = the_slide["pageElements"]
boxes = [e for e in elements if e.get("shape", {}).get("shapeType") == "RECTANGLE"]
if len(boxes) != len(df_features):
    sys.exit(f"found {len(boxes)} boxes for {len(df_features)} features: the slide has changed, stopping")

requests = []
for box, row in zip(boxes, df_features.itertuples()):
    label = short(row.label)
    if text_of(box).replace(" ★", "") != label:
        sys.exit(f"box {box['objectId']} says {text_of(box)!r}, expected {label!r}: stopping")
    fill, line, color = {"actionable": [RED, None, WHITE], "abstract": [PINK, None, DARK],
                         "fixed": [WHITE, "BDBDBD", BODY]}[row.actionability]
    outline = ({"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(line)}}}, "weight": {"magnitude": 0.75, "unit": "PT"}}
               if line else {"propertyState": "NOT_RENDERED"})
    requests += [{"updateShapeProperties": {"objectId": box["objectId"],
                                            "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}},
                                                                "outline": outline},
                                            "fields": "shapeBackgroundFill,outline"}}]
    new_label = label + (" ★" if row.rough_tag else "")
    if text_of(box) != new_label:
        requests += replace_text(box["objectId"], new_label)
    requests += [{"updateTextStyle": {"objectId": box["objectId"], "style": {"foregroundColor": {"opaqueColor": {"rgbColor": rgb(color)}}},
                                      "fields": "foregroundColor"}}]

title = next(e for e in elements if text_of(e) in OLD_TITLES)
subtitle = next(e for e in elements if text_of(e).startswith(("Red = can become advice", "Red = can change")))
note = next(e for e in elements if text_of(e).startswith(("Never suggested", "★ = concrete")))
requests += replace_text(title["objectId"], TITLE) + replace_text(subtitle["objectId"], SUBTITLE) + replace_text(note["objectId"], NOTE)
slides.batchUpdate(presentationId=DECK, body={"requests": requests}).execute()
set_notes(the_slide["objectId"], NOTES)
print("updated", the_slide["objectId"])
