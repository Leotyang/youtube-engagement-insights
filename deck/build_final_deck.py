"""Build the final presentation in the team's copy of the YouTube template (Google Slides), through the service account.

    python deck/build_final_deck.py            # (re)build every slide whose id starts with "fd"
    python deck/build_final_deck.py --cleanup  # once happy: delete the template's sample slides and the base slides

Content slides are copies of four base slides cut from the template (white, red, red with a card, cover), so the
template's look carries over; everything on top is native shapes, text and tables, so teammates can edit it. Charts are
PNGs from deck/make_figures.py, inserted from the public GitHub repo at a fixed commit (Slides needs a public URL)."""
import os
import sys

from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from slides_api import IN, rgb, slides  # noqa: E402

DECK = "1-C4-3Wviz7567KTJJBUil7sYJ9Yi1eNH2Zn_oi8z9lg"
FIGURE_COMMIT = "5e7e0defbbf5d249f3f5e58ddb41322f852d996b"
FIGURE_URL = f"https://raw.githubusercontent.com/Leotyang/youtube-engagement-insights/{FIGURE_COMMIT}/docs/figures/"
FIGURE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "docs", "figures")
# Cleaned template slides that new slides are copied from; --cleanup deletes them, so restore them before rebuilding.
# Since 2026-12-10 the live deck no longer matches this script: most slides were re-created with new ids (h26888...) and
# teammates edit it by hand, so a rebuild would wipe their edits. Change the live deck in place instead
# (deck/update_feature_slide.py is an example).
BASES = {"white": "zz_test_white", "red": "zz_test_red", "card": "zz_test_red2", "cover": "zz_test_cover"}
TEMPLATE_ATTRIBUTION = "g3193b015d38_2_479"
RED, DARK, BODY, MUTED, LIGHT, WHITE, GREEN, AMBER = "FF0F16", "393838", "595959", "8A8A8A", "F2F2F2", "FFFFFF", "2E7D32", "E08A00"
PINK = "FFC9CB"
TITLE_FONT, BODY_FONT = "Roboto", "Albert Sans"


def props(page, x, y, w, h, flip_x=False, flip_y=False):
    return {"pageObjectId": page, "size": {"width": {"magnitude": max(w, 0.001) * IN, "unit": "EMU"},
                                           "height": {"magnitude": max(h, 0.001) * IN, "unit": "EMU"}},
            "transform": {"scaleX": -1 if flip_x else 1, "scaleY": -1 if flip_y else 1, "translateX": x * IN, "translateY": y * IN, "unit": "EMU"}}


def text(page, oid, x, y, w, h, runs, size=11, color=BODY, font=BODY_FONT, bold=False, align="START", valign="TOP", space_below=0,
         line_spacing=100):
    """runs: a string, or a list of [text, style] with style keys bold, color, size, font, italic."""
    if isinstance(runs, str):
        runs = [[runs, {}]]
    full = "".join(piece for piece, _ in runs)
    requests = [{"createShape": {"objectId": oid, "shapeType": "TEXT_BOX", "elementProperties": props(page, x, y, w, h)}},
                {"insertText": {"objectId": oid, "text": full}},
                {"updateTextStyle": {"objectId": oid, "style": {"fontFamily": font, "fontSize": {"magnitude": size, "unit": "PT"}, "bold": bold,
                                                                 "foregroundColor": {"opaqueColor": {"rgbColor": rgb(color)}}},
                                     "fields": "fontFamily,fontSize,foregroundColor,bold"}},
                {"updateParagraphStyle": {"objectId": oid, "style": {"alignment": align, "spaceBelow": {"magnitude": space_below, "unit": "PT"},
                                                                     "lineSpacing": line_spacing},
                                          "fields": "alignment,spaceBelow,lineSpacing"}},
                {"updateShapeProperties": {"objectId": oid, "shapeProperties": {"contentAlignment": valign}, "fields": "contentAlignment"}}]
    start = 0
    for piece, style in runs:
        end = start + len(piece)
        payload, fields = {}, []
        for key, api_key in [["bold", "bold"], ["italic", "italic"]]:
            if key in style:
                payload[api_key] = style[key]
                fields.append(api_key)
        if "color" in style:
            payload["foregroundColor"] = {"opaqueColor": {"rgbColor": rgb(style["color"])}}
            fields.append("foregroundColor")
        if "size" in style:
            payload["fontSize"] = {"magnitude": style["size"], "unit": "PT"}
            fields.append("fontSize")
        if "font" in style:
            payload["fontFamily"] = style["font"]
            fields.append("fontFamily")
        if fields and end > start:
            requests.append({"updateTextStyle": {"objectId": oid, "textRange": {"type": "FIXED_RANGE", "startIndex": start, "endIndex": end},
                                                 "style": payload, "fields": ",".join(fields)}})
        start = end
    return requests


def box(page, oid, x, y, w, h, fill=WHITE, line=None, shape="RECTANGLE", weight=0.75):
    outline = ({"outlineFill": {"solidFill": {"color": {"rgbColor": rgb(line)}}}, "weight": {"magnitude": weight, "unit": "PT"}}
               if line else {"propertyState": "NOT_RENDERED"})
    return [{"createShape": {"objectId": oid, "shapeType": shape, "elementProperties": props(page, x, y, w, h)}},
            {"updateShapeProperties": {"objectId": oid, "shapeProperties": {"shapeBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}},
                                                                            "outline": outline}, "fields": "shapeBackgroundFill,outline"}}]


def label_box(page, oid, x, y, w, h, label, fill=WHITE, line=None, size=9, color=DARK, bold=False, shape="RECTANGLE", align="CENTER"):
    """A filled shape with centered text inside it."""
    requests = box(page, oid, x, y, w, h, fill, line, shape)
    requests += [{"insertText": {"objectId": oid, "text": label}},
                 {"updateTextStyle": {"objectId": oid, "style": {"fontFamily": BODY_FONT, "fontSize": {"magnitude": size, "unit": "PT"}, "bold": bold,
                                                                  "foregroundColor": {"opaqueColor": {"rgbColor": rgb(color)}}},
                                      "fields": "fontFamily,fontSize,foregroundColor,bold"}},
                 {"updateParagraphStyle": {"objectId": oid, "style": {"alignment": align}, "fields": "alignment"}},
                 {"updateShapeProperties": {"objectId": oid, "shapeProperties": {"contentAlignment": "MIDDLE"}, "fields": "contentAlignment"}}]
    return requests


def arrow(page, oid, x1, y1, x2, y2, color=MUTED, weight=1.25):
    return [{"createLine": {"objectId": oid, "lineCategory": "STRAIGHT",
                            "elementProperties": props(page, x1, y1, abs(x2 - x1), abs(y2 - y1), flip_x=x2 < x1, flip_y=y2 < y1)}},
            {"updateLineProperties": {"objectId": oid, "lineProperties": {"endArrow": "OPEN_ARROW", "weight": {"magnitude": weight, "unit": "PT"},
                                                                          "lineFill": {"solidFill": {"color": {"rgbColor": rgb(color)}}}},
                                      "fields": "endArrow,weight,lineFill"}}]


def image(page, oid, name, x, y, w=None, h=None):
    """Insert docs/figures/<name>; give w or h and the other follows the PNG's shape."""
    width_px, height_px = Image.open(os.path.join(FIGURE_DIR, name)).size
    if w is None:
        w = h * width_px / height_px
    if h is None:
        h = w * height_px / width_px
    return [{"createImage": {"objectId": oid, "url": FIGURE_URL + name, "elementProperties": props(page, x, y, w, h)}}]


def table(page, oid, x, y, col_widths, rows, size=8, header_fill=DARK, row_height=0.28, first_col_bold=False, fills=None):
    """rows[0] is the header. fills: optional {(row, col): hex} for cell backgrounds."""
    n_rows, n_cols = len(rows), len(col_widths)
    requests = [{"createTable": {"objectId": oid, "rows": n_rows, "columns": n_cols,
                                 "elementProperties": props(page, x, y, sum(col_widths), row_height * n_rows)}}]
    for col, width in enumerate(col_widths):
        requests.append({"updateTableColumnProperties": {"objectId": oid, "columnIndices": [col],
                                                         "tableColumnProperties": {"columnWidth": {"magnitude": width * IN, "unit": "EMU"}},
                                                         "fields": "columnWidth"}})
    for row_index, row in enumerate(rows):
        for col, value in enumerate(row):
            if value == "":
                continue
            cell = {"rowIndex": row_index, "columnIndex": col}
            requests.append({"insertText": {"objectId": oid, "cellLocation": cell, "text": value}})
            header = row_index == 0
            requests.append({"updateTextStyle": {"objectId": oid, "cellLocation": cell, "textRange": {"type": "ALL"},
                                                 "style": {"fontFamily": BODY_FONT, "fontSize": {"magnitude": size, "unit": "PT"},
                                                           "bold": header or (first_col_bold and col == 0),
                                                           "foregroundColor": {"opaqueColor": {"rgbColor": rgb(WHITE if header else DARK)}}},
                                                 "fields": "fontFamily,fontSize,bold,foregroundColor"}})
    requests.append({"updateTableCellProperties": {"objectId": oid, "tableRange": {"location": {"rowIndex": 0, "columnIndex": 0}, "rowSpan": 1,
                                                                                   "columnSpan": n_cols},
                                                   "tableCellProperties": {"tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(header_fill)}}},
                                                                           "contentAlignment": "MIDDLE"},
                                                   "fields": "tableCellBackgroundFill,contentAlignment"}})
    requests.append({"updateTableCellProperties": {"objectId": oid, "tableRange": {"location": {"rowIndex": 1, "columnIndex": 0}, "rowSpan": n_rows - 1,
                                                                                   "columnSpan": n_cols},
                                                   "tableCellProperties": {"tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(WHITE)}}},
                                                                           "contentAlignment": "MIDDLE"},
                                                   "fields": "tableCellBackgroundFill,contentAlignment"}})
    for (row_index, col), fill in (fills or {}).items():
        requests.append({"updateTableCellProperties": {"objectId": oid, "tableRange": {"location": {"rowIndex": row_index, "columnIndex": col},
                                                                                       "rowSpan": 1, "columnSpan": 1},
                                                       "tableCellProperties": {"tableCellBackgroundFill": {"solidFill": {"color": {"rgbColor": rgb(fill)}}}},
                                                       "fields": "tableCellBackgroundFill"}})
    requests.append({"updateTableBorderProperties": {"objectId": oid, "borderPosition": "ALL",
                                                     "tableBorderProperties": {"tableBorderFill": {"solidFill": {"color": {"rgbColor": rgb("D9D9D9")}}},
                                                                               "weight": {"magnitude": 0.75, "unit": "PT"}},
                                                     "fields": "tableBorderFill,weight"}})
    return requests


def header(page, section, title, subtitle=None, color=DARK, tag_color=RED, sub_color=BODY):
    requests = text(page, page + "_tag", 0.55, 0.22, 6.5, 0.25, section.upper(), size=9, color=tag_color, bold=True)
    requests += text(page, page + "_title", 0.55, 0.42, 7.6, 0.5, title, size=21, color=color, font=TITLE_FONT, bold=True)
    if subtitle:
        requests += text(page, page + "_sub", 0.55, 0.92, 8.6, 0.3, subtitle, size=10.5, color=sub_color)
    return requests


def card(page, oid, x, y, w, h, heading, body, number=None, heading_size=11, body_size=9, fill=WHITE, line="E0E0E0"):
    requests = box(page, oid, x, y, w, h, fill, line, "ROUND_RECTANGLE")
    top = y + 0.1
    if number:
        requests += text(page, oid + "_n", x + 0.12, top, 0.6, 0.35, number, size=18, color=RED, font=TITLE_FONT, bold=True)
        top += 0.38
    requests += text(page, oid + "_h", x + 0.12, top, w - 0.24, 0.3, heading, size=heading_size, color=DARK, bold=True)
    requests += text(page, oid + "_b", x + 0.12, top + 0.3, w - 0.24, h - (top - y) - 0.35, body, size=body_size, color=BODY, line_spacing=105)
    return requests


def stat(page, oid, x, y, w, big, label, big_size=26, color=RED, label_color=BODY, label_size=9):
    return (text(page, oid + "_big", x, y, w, 0.5, big, size=big_size, color=color, font=TITLE_FONT, bold=True)
            + text(page, oid + "_label", x, y + 0.52, w, 0.6, label, size=label_size, color=label_color, line_spacing=105))


# ---------------------------------------------------------------------------------------------------------------
# Slides: [id, base, builder, speaker notes]


def s_cover(p):
    r = text(p, p + "_kicker", 0.6, 1.25, 5.8, 0.3, "DSO 585 DATA-DRIVEN CONSULTING  ·  FINAL PRESENTATION", size=9, color=RED, bold=True)
    r += text(p, p + "_title", 0.6, 1.55, 5.2, 1.4, "What should I try in my next video?", size=34, color=DARK, font=TITLE_FONT, bold=True,
              line_spacing=95)
    r += text(p, p + "_sub", 0.6, 2.95, 4.9, 0.7, "Per-channel advice for YouTube creators, learned from 3,594 videos and tested on later uploads",
              size=13, color=BODY, line_spacing=110)
    r += text(p, p + "_date", 0.6, 3.75, 5.6, 0.3, "December 10, 2026", size=10, color=MUTED)
    return r


def s_problem(p):
    r = text(p, p + "_title", 0.75, 1.45, 4.3, 1.2, "Creators bet on every upload", size=30, color=WHITE, font=TITLE_FONT, bold=True, line_spacing=95)
    r += text(p, p + "_lead", 0.78, 2.65, 4.0, 0.6, "Length, format, tone, hooks: every video is a guess, and YouTube only reports the result.",
              size=12, color=WHITE, bold=True, line_spacing=110)
    r += text(p, p + "_body", 0.78, 3.35, 4.0, 1.0, "Independent creators decide alone, one video at a time, with many things changing at once. "
              "Our question: which of their own choices go with more views?", size=10, color="F2F2F2", line_spacing=115)
    r += box(p, p + "_card", 5.35, 0.65, 3.2, 4.3, WHITE, None, "ROUND_RECTANGLE")
    points = [["01", "Your channel matters most", "The channel itself explains ~70% of view differences, so comparing with other creators misleads."],
              ["02", "Analytics show what, not why", "Studio reports views and retention, not which choices drove them."],
              ["03", "Tips are generic", "\"Use a strong hook\" ignores what your own audience responds to."],
              ["04", "Hard to learn alone", "One upload at a time, with topic, timing and luck all mixed in."]]
    for index, (number, heading, body) in enumerate(points):
        top = 0.85 + index * 1.0
        r += text(p, f"{p}_n{index}", 5.5, top, 0.5, 0.4, number, size=18, color=RED, font=TITLE_FONT, bold=True)
        r += text(p, f"{p}_h{index}", 6.05, top + 0.02, 2.4, 0.3, heading, size=10.5, color=DARK, bold=True)
        r += text(p, f"{p}_b{index}", 6.05, top + 0.3, 2.4, 0.62, body, size=8.5, color=BODY, line_spacing=105)
    return r


def s_offer(p):
    r = header(p, "01 · Why", "Three changes to try, from your own videos",
               "Unit: one long-form video (3 to 30 minutes)  ·  outcome: views at day 7  ·  decision owner: the creator")
    cards = [["Understand", "See which of your own content choices went with more views a week after upload."],
             ["Control", "Only things you can change: format, style, tone, length. Never your niche."],
             ["Check", "Every tip comes with how often tips like it held up on later videos."]]
    for index, (heading, body) in enumerate(cards):
        r += card(p, f"{p}_c{index}", 0.55 + index * 2.98, 1.35, 2.8, 1.5, heading, body, number=f"0{index + 1}", body_size=9.5)
    r += box(p, p + "_ex", 1.45, 3.0, 7.1, 1.25, LIGHT, None, "ROUND_RECTANGLE")
    r += text(p, p + "_ex_h", 1.6, 3.08, 6.8, 0.3, [["Example: First We Feast (Hot Ones), 153 videos", {"bold": True, "color": DARK}]], size=10.5)
    examples = [["1", "Longer videos", "+11% per doubling"], ["2", "More skit", "+5% per trait point"], ["3", "More gameplay", "+5% per trait point"]]
    for index, (number, change, size) in enumerate(examples):
        r += text(p, f"{p}_ex{index}", 1.6 + index * 2.3, 3.45, 2.2, 0.7,
                  [[number + "  ", {"bold": True, "color": RED, "size": 16, "font": TITLE_FONT}], [change + "\n", {"bold": True, "color": DARK}],
                   [size, {"color": BODY, "size": 9}]], size=11)
    return r


def s_alternatives(p):
    r = header(p, "01 · Why", "Today's tools don't say what to change",
               "Our tool is the only option here that is specific to the channel, about content, and tested on later videos")
    rows = [["Option", "What it tells you", "Specific to your channel", "About content choices", "Tested on later videos"],
            ["YouTube Studio analytics", "Views, retention, traffic sources per video", "Yes", "No", "No"],
            ["Keyword and SEO tools (vidIQ, TubeBuddy)", "Search terms, titles, tags, competitor stats", "Partly", "Mostly metadata", "Not shown"],
            ["Best-practice guides and courses", "General rules from other creators", "No", "Yes", "Not shown"],
            ["Asking an AI chatbot", "Plausible tips, no link to your numbers", "Only if you describe it", "Yes", "No"],
            ["Our tool", "Which of your own content choices went with more views", "Yes", "Yes: 76 traits, length", "Yes: 65% right vs 50% random"]]
    r += table(p, p + "_t", 0.55, 1.45, [2.1, 2.5, 1.25, 1.35, 1.7], rows, size=8.5, row_height=0.42, first_col_bold=True,
               fills={(5, col): "FFE5E6" for col in range(5)})
    r += text(p, p + "_note", 1.4, 4.3, 7.9, 0.3, "Studio and SEO tools stay useful for the 'what'; we add the 'what to try next' from the creator's own history.",
              size=9, color=MUTED)
    return r


def s_literature(p):
    r = header(p, "01 · Why", "What research and industry already show",
               "We build on four findings; none gives a creator tested, channel-specific content advice")
    cards = [["Early views predict later ones", "Szabo and Huberman (2010), Communications of the ACM",
              "Early view counts track long-run popularity closely.", "So day-7 views is a fair outcome."],
             ["Emotion drives sharing", "Berger and Milkman (2012), Journal of Marketing Research",
              "High-arousal content (awe, anger, suspense) is shared more.", "So we tag tone, hooks and format, not just metadata."],
             ["YouTube ranks by watch time", "Covington, Adams and Sargin (2016), RecSys",
              "The recommender predicts expected watch time per video.", "So length and format can move views."],
             ["Creators already run tests", "YouTube Test and Compare (2024); vidIQ, TubeBuddy",
              "Thumbnail and title tests are now built into Studio.", "So 'try one change, then check' fits how creators work."]]
    for index, (heading, source, finding, use) in enumerate(cards):
        x = 0.55 + index * 2.25
        r += box(p, f"{p}_c{index}", x, 1.4, 2.1, 2.5, LIGHT, None, "ROUND_RECTANGLE")
        r += text(p, f"{p}_c{index}_t", x + 0.12, 1.5, 1.86, 2.6,
                  [[heading + "\n", {"bold": True, "color": DARK, "size": 10.5}], [source + "\n\n", {"color": MUTED, "size": 7.5}],
                   [finding + "\n\n", {}], [use, {"bold": True, "color": RED}]], size=9, color=BODY, line_spacing=110)
    r += text(p, p + "_note", 1.4, 4.2, 8.0, 0.4, "Methods: ridge regression (Hoerl and Kennard, 1970); time-ordered backtests, standard in forecasting "
              "(Hyndman and Athanasopoulos, 2021).", size=8, color=MUTED)
    return r


def s_pipeline(p):
    r = header(p, "02 · Data", "A nightly pipeline logs every video, every day",
               "GitHub Actions runs two jobs a night; BigQuery is the single store; the model reads one table built from it")
    columns = [[0.55, "SOURCES"], [2.35, "NIGHTLY JOBS"], [4.15, "BIGQUERY  (dataset youtube)"], [6.3, "MODEL"], [8.1, "APP"]]
    for index, (x, label) in enumerate(columns):
        r += text(p, f"{p}_col{index}", x, 1.3, 2.0, 0.25, label, size=8, color=MUTED, bold=True)
    sources = [["Google Sheet", "53 channels, 79 trait definitions"], ["YouTube Data API", "video details, view counts"],
               ["Gemini 3.1 Flash-Lite", "watches each video, scores 79 traits"]]
    for index, (heading, body) in enumerate(sources):
        y = 1.6 + index * 0.85
        r += box(p, f"{p}_s{index}", 0.55, y, 1.55, 0.7, WHITE, RED)
        r += text(p, f"{p}_s{index}_t", 0.62, y + 0.05, 1.45, 0.62, [[heading + "\n", {"bold": True, "color": RED, "size": 9}], [body, {}]], size=7.5,
                  color=BODY)
    jobs = [["Ingest job", "09:00 UTC: refresh channels and videos, write today's snapshot"], ["Tagging job", "10:00 UTC: tag new videos (~$0.01 each)"]]
    for index, (heading, body) in enumerate(jobs):
        y = 1.75 + index * 1.15
        r += box(p, f"{p}_j{index}", 2.35, y, 1.6, 0.85, "FFE5E6", RED)
        r += text(p, f"{p}_j{index}_t", 2.42, y + 0.05, 1.5, 0.78, [[heading + "\n", {"bold": True, "color": RED, "size": 9}], [body, {}]], size=7.5,
                  color=BODY)
    tables = [["channels", "1 row per channel"], ["videos", "15,025 videos, latest details"], ["Daily video snapshots", "688K rows: video x day, 49 days"],
              ["Daily channel snapshots", "channel x day"], ["AI tags", "13,680 videos x 79 traits"]]
    for index, (heading, body) in enumerate(tables):
        y = 1.6 + index * 0.52
        r += box(p, f"{p}_b{index}", 4.15, y, 1.9, 0.45, WHITE, DARK)
        r += text(p, f"{p}_b{index}_t", 4.2, y + 0.02, 1.85, 0.42, [[heading + "\n", {"bold": True, "color": DARK, "size": 8.5}], [body, {}]], size=7,
                  color=BODY)
    r += box(p, p + "_mart", 6.3, 1.6, 1.6, 0.95, DARK, None)
    r += text(p, p + "_mart_t", 6.36, 1.64, 1.5, 0.9, [["Model table\n", {"bold": True, "size": 8.5}], ["one row per video: 3,594 rows, day-7 views + 105 features", {}]],
              size=7.5, color=WHITE)
    r += box(p, p + "_model", 6.3, 2.75, 1.6, 0.95, "FFE5E6", RED)
    r += text(p, p + "_model_t", 6.36, 2.79, 1.5, 0.9, [["Channel models\n", {"bold": True, "color": RED, "size": 8.5}],
                                                        ["23 ridge models, backtests, top-3 advice", {}]], size=7.5, color=BODY)
    r += box(p, p + "_app", 8.1, 2.75, 1.3, 0.95, RED, None)
    r += text(p, p + "_app_t", 8.15, 2.79, 1.2, 0.9, [["Streamlit app\n", {"bold": True, "size": 8.5}], ["reads exported model files", {}]], size=7.5,
              color=WHITE)
    r += arrow(p, p + "_a1", 2.1, 1.95, 2.35, 2.1) + arrow(p, p + "_a2", 2.1, 2.8, 2.35, 2.25) + arrow(p, p + "_a3", 2.1, 3.65, 2.35, 3.3)
    r += arrow(p, p + "_a4", 3.15, 2.6, 3.15, 2.9)
    r += arrow(p, p + "_a5", 3.95, 2.1, 4.15, 1.95) + arrow(p, p + "_a6", 3.95, 2.2, 4.15, 2.95) + arrow(p, p + "_a7", 3.95, 3.35, 4.15, 3.85)
    r += arrow(p, p + "_a8", 6.05, 2.4, 6.3, 2.1) + arrow(p, p + "_a9", 7.1, 2.55, 7.1, 2.75) + arrow(p, p + "_a10", 7.9, 3.22, 8.1, 3.22)
    r += text(p, p + "_note", 4.15, 4.25, 5.2, 0.35, "Reruns overwrite the same day, so a missed night can be replayed without duplicates.",
              size=8, color=MUTED)
    return r


def s_data(p):
    r = header(p, "02 · Data", "From 15,025 videos to 3,594 we can learn from",
               "Everything is frozen on the December 9 snapshot so every number in this deck can be reproduced")
    stats = [["53", "channels on the team's list"], ["15,025", "videos tracked, uploaded in the past year"],
             ["688K", "daily snapshots over 49 days (Oct 15 to Dec 9)"], ["13,680", "videos tagged by AI on 79 traits (~$132 in total)"]]
    for index, (big, label) in enumerate(stats):
        r += stat(p, f"{p}_st{index}", 0.55 + index * 2.25, 1.35, 2.1, big, label, big_size=24)
    steps = ["Tagged, up to 30 min", "Long-form: over 3 min", "At least 7 days old", "25+ such videos on the channel"]
    for index, step in enumerate(steps):
        x = 0.55 + index * 1.75
        r += label_box(p, f"{p}_f{index}", x, 2.75, 1.6, 0.6, step, fill=LIGHT, size=8.5, color=DARK)
        r += arrow(p, f"{p}_fa{index}", x + 1.6, 3.05, x + 1.75, 3.05)
    r += label_box(p, p + "_final", 7.55, 2.6, 1.85, 0.9, "3,594 videos\n23 channels", fill=RED, size=12, color=WHITE, bold=True)
    r += text(p, p + "_detail", 0.55, 3.6, 8.9, 0.6,
              "Per channel: 27 (Taylor Bell) to 907 videos (Club 520 Podcast), median 69. Views at day 7 were recorded directly for 431 videos; "
              "the other 3,163 were first seen later and get an estimate (next slides).", size=9.5, color=BODY, line_spacing=115)
    return r


SHORT = {"Podcast / Long-Form Conversation": "Podcast", "Q&A / Audience Participation": "Q&A", "Documentary / Investigation": "Documentary",
         "Explainer / Video Essay": "Explainer", "Livestream / Stream Highlights": "Livestream", "Collaboration / Guest Feature": "Collaboration",
         "Unboxing / First Look": "Unboxing", "Listicle / Ranking": "Listicle", "Travel / Exploration": "Travel", "Music / Performance": "Music perf.",
         "Taste Test / Tasting": "Taste test", "Inspirational / Motivational": "Inspirational", "Wholesome / Feel-Good": "Wholesome",
         "Suspense / Cliffhanger": "Suspense", "Edgy / Shock Value": "Edgy", "Calm / Relaxing": "Calm", "Celebrity / Notable Guest": "Celebrity guest",
         "Seasonal / Holiday Tie-In": "Seasonal", "Series / Recurring Format": "Series", "Giveaway / Generosity": "Giveaway",
         "On-Screen Text / Captions": "On-screen text", "Music / Sound Design": "Sound design", "Lifestyle & Personal Life": "Lifestyle",
         "Education & Science": "Education", "True Crime & Mystery": "True crime", "Finance & Business": "Finance", "Beauty & Fashion": "Beauty",
         "Fitness & Health": "Fitness", "Food & Cooking": "Food", "News & Politics": "News, politics", "Cars & Vehicles": "Cars",
         "Pets & Animals": "Pets", "DIY & Crafts": "DIY", "Music (Subject)": "Music", "Video length (doubled)": "Length",
         "Title length (+10 characters)": "Title length", "Description length (+100 characters)": "Description", "YouTube tags (+5)": "Tag count",
         "Has uploaded captions": "Captions", "Declares paid placement": "Paid placement", "Licensed content": "Licensed", "Made for kids": "For kids",
         "Upload at night (0-6 PT)": "Night upload", "Upload in the morning (6-12 PT)": "Morning upload",
         "Upload in the evening (18-24 PT)": "Evening upload", "Upload date (years)": "Upload date", "Advice / Tips": "Advice, tips",
         "Behind the Scenes": "Behind scenes", "Curiosity-Gap Hook": "Curiosity hook", "Community Callbacks": "Callbacks",
         "Trend Participation": "Trend", "Transformation": "Transform.", "Visual Dependency": "Visual depend.", "News / Update": "News update",
         "Location Variety": "Locations", "Category: Autos & Vehicles": "Autos", "Category: People & Blogs": "People, blogs",
         "Category: Howto & Style": "Howto, style", "Category: Science & Technology": "Sci, tech", "Category: News & Politics": "News, politics",
         "Category: Entertainment": "Entertain.", "Category: Music": "Music"}


HEADER_NAMES = {"Subject matter": "Subject", "Tone and Emotion": "Tone", "Production": "Prod.", "Audience Hooks": "Hooks",
                "Length and text": "Length", "Upload time": "Upload", "YouTube category": "Genre"}


def s_features(p):
    import pandas as pd
    df_features = pd.read_csv(os.path.join(FIGURE_DIR, "..", "..", "dashboard", "model", "channel_features.csv"))

    def short(label):
        label = SHORT.get(label, label).split(" / ")[0].replace(" & ", ", ")
        for prefix in ["Category: ", "Upload on "]:
            label = label.replace(prefix, "")
        return label[:3] if label in ["Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"] else label

    r = header(p, "02 · Data", "105 features: what a creator can change",
               "Red = can change (64).  Pink = changeable but vague, hard to tag (12).  White = fixed, a control only (29)")
    groups = [["Format", 3], ["Subject matter", 2], ["Tone and Emotion", 1], ["Production", 1], ["Audience Hooks", 1],
              ["Length and text|Time control", 1], ["Flags", 1], ["Upload time", 1], ["YouTube category", 1]]
    pitch, box_w, box_h, row_pitch, top = 8.9 / 12, 0.69, 0.205, 0.235, 1.72
    r += text(p, p + "_ai", 0.55, 1.27, 5.9, 0.2, "SCORED BY GEMINI FROM THE VIDEO ITSELF (76 TRAITS, 0 TO 4, OR YES OR NO)", size=7.5, color=RED, bold=True)
    r += text(p, p + "_api", 0.55 + 8 * pitch, 1.27, 3.0, 0.2, "FROM THE YOUTUBE API (29)", size=7.5, color=DARK, bold=True)
    column = 0
    for group, width in groups:
        names = group.split("|")
        df_group = df_features[df_features["group"].isin([name if name != "Subject matter" else "Subject Matter" for name in names])]
        r += text(p, f"{p}_g{column}", 0.55 + column * pitch, 1.47, pitch * width, 0.22, f"{HEADER_NAMES.get(names[0], names[0])} ({len(df_group)})",
                  size=6.5, color=DARK, bold=True)
        per_column = -(-len(df_group) // width)
        for index, row in enumerate(df_group.itertuples()):
            x = 0.55 + (column + index // per_column) * pitch
            y = top + (index % per_column) * row_pitch
            fill, line, color = {"actionable": [RED, None, WHITE], "abstract": [PINK, None, DARK],
                                 "fixed": [WHITE, "BDBDBD", BODY]}[row.actionability]
            r += label_box(p, f"{p}_x{column}_{index}", x, y, box_w, box_h, short(row.label) + (" ★" if row.rough_tag else ""),
                           fill=fill, line=line, size=5.5, color=color)
        column += width
    r += text(p, p + "_note", 1.35, 4.42, 7.2, 0.4,
              "★ = concrete, but the AI tagged it unreliably. Fixed: subject and genre (the niche), upload date (the channel's growth "
              "trend), and legal labels. Advice today picks from 42: the reliably tagged traits plus length and title length.",
              size=8, color=MUTED, line_spacing=110)
    return r


def s_tags(p):
    r = header(p, "02 · Data", "Only reliably tagged traits become advice",
               "We hand-tagged 23 videos and compared Gemini's scores with ours, trait by trait")
    r += stat(p, p + "_st0", 0.55, 1.4, 2.0, "0.69", "rank agreement with human tags within a video (1 = same order)")
    r += stat(p, p + "_st1", 2.75, 1.4, 2.0, "63%", "exact match on the 0-4 score: no better than scoring everything 0")
    r += stat(p, p + "_st2", 4.95, 1.4, 2.0, "88%", "Gemini agrees with itself when re-tagging: consistent, if not 'human'")
    rows = [["Trait group (by agreement with humans)", "Traits", "Used how"],
            ["Trust", "26", "Can be suggested"],
            ["Recalibrate (right order, wrong level)", "26", "Can be suggested, size flagged as rough"],
            ["Drop or redefine", "23", "Control only, never suggested"],
            ["Too rare to judge", "1", "Control only"]]
    r += table(p, p + "_t", 0.55, 2.75, [2.9, 0.7, 2.6], rows, size=8.5, row_height=0.3)
    r += box(p, p + "_m", 7.1, 1.4, 2.35, 2.95, LIGHT, None, "ROUND_RECTANGLE")
    r += text(p, p + "_m_t", 7.22, 1.5, 2.15, 2.8,
              [["Model choice\n", {"bold": True, "color": DARK, "size": 10.5}],
               ["Same 23 videos, four Gemini models. The best (Pro) matched humans slightly better (69% vs 63% exact) "
                "at about 10 times the cost: over $1,000 to re-tag everything.\n\n", {}],
               ["Kept Flash-Lite: ~$0.01 per video.", {"bold": True, "color": RED}]], size=8.5, color=BODY, line_spacing=110)
    return r


def s_rows(p):
    r = header(p, "03 · Model", "Each video becomes one row: views at day 7",
               "Day 7 is when a creator can judge a video; it also puts old and new videos on the same footing")
    r += text(p, p + "_l", 0.55, 1.35, 4.2, 0.25, "Daily snapshots: one row per video per day", size=9.5, color=DARK, bold=True)
    snap = [["Video", "Snapshot", "Age (days)", "Views"],
            ["Hot Ones Game Night", "Dec 8", "6.1", "2,638,893"],
            ["Hot Ones Game Night", "Dec 9", "7.2", "2,763,031"],
            ["Penélope Cruz | Hot Ones", "Oct 15", "104.6", "1,258,175"],
            ["Penélope Cruz | Hot Ones", "Oct 21", "111.2", "1,267,246"]]
    r += table(p, p + "_t1", 0.55, 1.62, [1.75, 0.75, 0.8, 0.85], snap, size=8, row_height=0.3)
    r += arrow(p, p + "_a", 4.85, 2.5, 5.25, 2.5, color=RED, weight=2.5)
    r += text(p, p + "_r", 5.35, 1.35, 4.1, 0.25, "Mart table: one row per video", size=9.5, color=DARK, bold=True)
    mart = [["Video", "Views at day 7", "Source", "Length", "Skit", "..."],
            ["Hot Ones Game Night", "2,736,490", "recorded", "29 min", "2", "..."],
            ["Penélope Cruz | Hot Ones", "950,595", "estimated", "23 min", "0", "..."]]
    r += table(p, p + "_t2", 5.35, 1.62, [1.25, 0.75, 0.75, 0.55, 0.45, 0.45], mart, size=7.5, row_height=0.3)
    r += card(p, p + "_c1", 0.55, 3.6, 4.2, 0.9, "Recorded (431 videos)",
              "Snapshots on both sides of day 7, at most 3 days apart: read day 7 off the line between them.", body_size=8.5)
    r += card(p, p + "_c2", 5.25, 3.6, 4.2, 0.9, "Estimated (3,163 videos)",
              "First seen after day 7 (tracking began Oct 15): move the earliest snapshot back to day 7 with a growth curve.", body_size=8.5)
    return r


def s_curve(p):
    r = header(p, "03 · Model", "A growth curve moves old videos back to day 7",
               "Fitted on 175,146 day-to-day changes from 3,885 long-form videos; tested on videos where day 7 was actually recorded")
    r += image(p, p + "_img", "final_growth_curve.png", 0.55, 1.3, w=6.6)
    r += stat(p, p + "_st0", 7.35, 1.35, 2.1, "6-12%", "typical error estimating day 7 from 14 to 45 days later (no bias)")
    r += stat(p, p + "_st1", 7.35, 2.5, 2.1, "7-17%", "error with no curve at all, always too high")
    r += text(p, p + "_st2", 7.35, 3.6, 2.1, 0.9, "A curve per channel was slightly more accurate but gave the same advice, so the simpler shared curve stays.",
              size=8.5, color=BODY, line_spacing=110)
    return r


def s_assumptions(p):
    r = header(p, "03 · Model", "Ten assumptions, and which we could check", None)
    rows = [["#", "We assume", "If wrong", "Checked?"],
            ["1", "Past patterns on a channel continue", "Advice goes stale", "Partly: held on later videos 57-65% of the time"],
            ["2", "Nothing unmeasured moves with a trait (topic, thumbnail)", "Credit goes to the wrong trait",
             "No: needs an experiment, hence 'worth trying'"],
            ["3", "Gemini's score reflects the real trait", "We advise on Gemini's reading", "Partly: 23 hand-tagged videos; weak traits never suggested"],
            ["4", "Each step on the 0-4 scale counts the same", "Step sizes off", "Partly"],
            ["5", "Traits work independently", "Combinations missed", "Partly: allowing combinations didn't help"],
            ["6", "Effects are percentages, the same for big and small videos", "Sizes off", "No: we don't promise sizes"],
            ["7", "Day-7 estimates are accurate", "Noisy outcome", "Yes: 6-12% typical error up to 45 days back"],
            ["8", "Channel growth is a straight line over upload date", "Growth credited to traits", "Fails: newest videos beat the line by ~47%"],
            ["9", "One penalty suits every channel", "Too cautious on some", "Partly: advice barely moved with the penalty"],
            ["10", "Our 23 channels resemble other creators", "Results don't carry over", "No: hand-picked, mostly large channels"]]
    status = {1: AMBER, 2: RED, 3: AMBER, 4: AMBER, 5: AMBER, 6: RED, 7: GREEN, 8: RED, 9: AMBER, 10: RED}
    fills = {(row, 3): {GREEN: "E3F1E4", AMBER: "FFF1DC", RED: "FFE5E6"}[color] for row, color in status.items()}
    r += table(p, p + "_t", 0.55, 1.05, [0.45, 3.2, 1.7, 3.55], rows, size=7, row_height=0.27, fills=fills)
    r += text(p, p + "_note", 1.4, 4.62, 8.0, 0.3, "Green = checked and holds; amber = partly checked; red = fails or can't be checked with this data.",
              size=8, color=MUTED)
    return r


def s_ridge(p):
    r = header(p, "03 · Model", "One small regression per channel",
               "Ridge regression, fitted separately for each of the 23 channels on its own videos")
    r += box(p, p + "_eq", 0.55, 1.35, 3.6, 0.75, LIGHT, None, "ROUND_RECTANGLE")
    r += text(p, p + "_eq_t", 0.65, 1.4, 3.45, 0.68,
              [["log(views at day 7)\n", {"bold": True, "color": DARK}], ["= channel average\n+ Σ slope × (feature − channel average)", {}]],
              size=9.5, color=BODY, align="CENTER", valign="MIDDLE")
    bullets = [["Why ridge: ", "about 100 features for 27 to 907 videos, so every slope is shrunk toward zero to avoid chasing noise."],
               ["Penalty 1,000: ", "picked by learning on each channel's oldest 60% of videos and checking on the next 20%."],
               ["Same yardstick: ", "features are rescaled by how much they vary within channels, so the penalty treats them alike."],
               ["Advice: ", "the 3 largest changes per step (one trait point, or double the length) that the creator can still make."]]
    for index, (lead, body) in enumerate(bullets):
        r += text(p, f"{p}_b{index}", 0.55, 2.25 + index * 0.55, 3.6, 0.55, [[lead, {"bold": True, "color": DARK}], [body, {}]], size=8.5, color=BODY,
                  line_spacing=105)
    r += image(p, p + "_img", "final_ridge_example.png", 4.35, 1.35, w=5.1)
    r += text(p, p + "_note", 4.35, 3.8, 5.1, 0.6, "Challenge and taste test score high, but this channel's typical video already scores 4 of 4, so they can't be "
              "advice. Elastic net was tested as an alternative and tied, so ridge stays.", size=8, color=MUTED, line_spacing=110)
    return r


def s_backtest(p):
    r = header(p, "04 · Testing", "We test the way the tool is used",
               "Per channel, in upload order. A random split would let the model peek at the future and looked 50% better than it is")
    r += image(p, p + "_img", "final_backtest_design.png", 0.55, 1.3, w=6.9)
    cards = [["Newest 20%", "One check that matches real use. 65 suggestions."],
             ["Three periods", "Same check at three points in time: no single lucky stretch. 190 suggestions."],
             ["Both pooled", "All 255 suggestions in one pile, recounted."]]
    for index, (heading, body) in enumerate(cards):
        r += card(p, f"{p}_c{index}", 7.6, 1.3 + index * 1.0, 1.85, 0.92, heading, body, heading_size=9.5, body_size=7.5)
    r += text(p, p + "_note", 0.55, 3.65, 6.9, 0.7,
              "Each check refits every channel's model on the grey part only, picks its top 3 changes, and scores them on the red part. "
              "Channels need at least 12 videos to learn from and 5 to test on.", size=9, color=BODY, line_spacing=115)
    return r


def s_right_direction(p):
    r = header(p, "04 · Testing", "Right direction: did the advice hold later?",
               "First We Feast, newest-20% check: the model never saw these 31 videos")
    r += image(p, p + "_img", "final_right_direction_example.png", 0.75, 1.3, w=8.4)
    steps = [["1", "Learn from the oldest 122 videos"], ["2", "Pick the top 3: longer, more skit, more animation"],
             ["3", "In the newest 31, correlate each feature with views"], ["4", "Same sign as the advice = right. Here 3 of 3"]]
    for index, (number, body) in enumerate(steps):
        x = 1.4 + index * 1.8
        r += text(p, f"{p}_s{index}", x, 4.22, 1.75, 0.5, [[number + "  ", {"bold": True, "color": RED, "size": 14, "font": TITLE_FONT}], [body, {}]],
                  size=8, color=DARK, line_spacing=105)
    return r


def s_results(p):
    r = header(p, "04 · Testing", "Right 6 times in 10; random advice, 5 in 10",
               "Every channel and every check, 23 channels")
    r += image(p, p + "_img", "final_right_direction_results.png", 0.55, 1.3, w=5.6)
    r += stat(p, p + "_st0", 6.45, 1.3, 3.0, "+13%", "more views at day 7 for new videos that followed the advice more closely than the rest "
              "(middle channel; random advice: −3%)")
    r += stat(p, p + "_st1", 6.45, 2.45, 3.0, "3%", "of view differences explained on the middle channel (13% pooled): most of what makes a video win "
              "isn't in our features")
    r += stat(p, p + "_st2", 6.45, 3.6, 3.0, "Ties", "elastic net and per-channel growth curves did no better, so the simpler choices stay")
    return r


def s_limits(p):
    r = text(p, p + "_title", 1.0, 0.95, 6.5, 0.6, "But we can't promise sizes, or causes", size=24, color=WHITE, font=TITLE_FONT, bold=True)
    points = [["01", "Patterns, not proof", "A trait can get credit for an unmeasured topic, thumbnail or promotion. So we say 'worth trying', and suggest testing one change at a time."],
              ["02", "Small effects", "On the middle channel the features explain about 3% of view differences. The direction holds better than the size."],
              ["03", "Channels are on the rise", "Each channel's newest videos beat its trend by ~47%. The app shows changes against your typical video, not view forecasts."],
              ["04", "Our channels are big", "23 hand-picked channels, median 4.9M subscribers. Small creators may differ."]]
    for index, (number, heading, body) in enumerate(points):
        top = 1.75 + index * 0.82
        r += text(p, f"{p}_n{index}", 1.0, top, 0.6, 0.4, number, size=18, color=WHITE, font=TITLE_FONT, bold=True)
        r += text(p, f"{p}_h{index}", 1.6, top + 0.02, 5.6, 0.3, heading, size=11, color=WHITE, bold=True)
        r += text(p, f"{p}_b{index}", 1.6, top + 0.3, 5.6, 0.5, body, size=8.5, color="FFE8E8", line_spacing=105)
    return r


def s_dashboard(p):
    r = header(p, "05 · Product", "The app: three things to try next", "Streamlit, reads the exported model files; demo next")
    r += box(p, p + "_frame", 0.55, 1.28, 4.85, 3.6, WHITE, "D9D9D9")
    r += image(p, p + "_img", "final_dashboard.png", 0.6, 1.31, h=3.54)
    items = [["Your typical video", "day-7 views of your typical and your last 10 videos, typical length"],
             ["3 things to try", "each with its size per step and where your typical video is now"],
             ["Try it", "sliders for the three changes; the estimate is against your typical video, not a forecast"],
             ["How sure we are", "the backtest numbers, in plain words"]]
    for index, (heading, body) in enumerate(items):
        r += text(p, f"{p}_i{index}", 5.7, 1.35 + index * 0.75, 3.75, 0.7,
                  [[f"{index + 1}  ", {"bold": True, "color": RED, "size": 14, "font": TITLE_FONT}], [heading + "\n", {"bold": True, "color": DARK}],
                   [body, {}]], size=9, color=BODY, line_spacing=105)
    return r


def s_value(p):
    r = header(p, "06 · Value", "What it could be worth to a creator",
               "Illustration. The +13% is a backtest pattern, not a proven lift: the pilot on the last slide would measure it")
    rows = [["Creator", "Day-7 views per video", "Videos per year", "If the gain is +2%", "If the gain is +13%"],
            ["Mid-size channel", "100,000", "96", "+192K views, $600-$1,000", "+1.2M views, $3,700-$6,200"],
            ["First We Feast-size", "780,000", "130", "+2.0M views, $6,100-$10,100", "+13.2M views, $40K-$66K"]]
    r += table(p, p + "_t", 0.55, 1.4, [1.6, 1.5, 1.15, 2.2, 2.4], rows, size=8.5, row_height=0.42, first_col_bold=True)
    r += text(p, p + "_assume", 0.55, 2.75, 8.9, 0.4, "Assumes $3-$5 of ad revenue per 1,000 views (varies a lot by niche) and counts day-7 views only; "
              "views keep coming after day 7 (about 1.4 times by day 180).", size=8.5, color=MUTED, line_spacing=110)
    r += stat(p, p + "_st0", 0.55, 3.3, 2.8, "~$0.01", "to tag one video; the rest runs on free tiers and course credit")
    r += stat(p, p + "_st1", 3.55, 3.3, 2.8, "65% vs 50%", "advice pointing the right way vs random changes (newest 20% check)")
    r += stat(p, p + "_st2", 6.55, 3.3, 2.9, "+13% vs −3%", "views gap for videos following the advice vs random advice")
    return r


def s_adoption(p):
    r = header(p, "06 · Value", "How creators use it, how we keep it honest", None)
    steps = [["Plan", "Open the app before planning a video; pick one of the three changes."],
             ["Upload", "Make the video with that one change; keep the rest as usual."],
             ["Check", "A week later, compare its day-7 views with your last 10 videos (shown in the app)."],
             ["Learn", "The nightly pipeline adds the video; the model refits with it."]]
    for index, (heading, body) in enumerate(steps):
        x = 0.55 + index * 2.25
        r += card(p, f"{p}_c{index}", x, 1.05, 2.05, 1.5, heading, body, number=f"0{index + 1}", body_size=8.5)
        if index < 3:
            r += arrow(p, f"{p}_a{index}", x + 2.05, 1.8, x + 2.25, 1.8, color=RED, weight=2)
    rows = [["We monitor", "How", "Act when"],
            ["Is the advice still right?", "Right-direction rate on each month's new videos", "It drops toward 50%"],
            ["Did the nightly jobs run?", "GitHub Actions status (runs were missed Nov 8 and Dec 1)", "A night is missed: rerun it"],
            ["Is the data fresh and sane?", "Videos per day, tagging cost per day", "Counts or cost jump"],
            ["Who can't get advice?", "Channels under 25 long-form videos", "Show 'not enough videos yet'"]]
    r += table(p, p + "_t", 0.55, 2.72, [2.2, 3.9, 2.8], rows, size=8, row_height=0.29)
    r += text(p, p + "_own", 1.4, 4.33, 8.0, 0.3, "Owner: the creator decides what to make; our team owns the pipeline, the model and these checks.",
              size=8.5, color=DARK, bold=True)
    return r


def s_ai(p):
    r = header(p, "06 · Value", "What AI did, what we decided, and how we checked", None)
    columns = [["AI did", ["Gemini watched each video and scored 79 traits (13,680 videos)",
                           "Claude Code wrote the pipeline, model and app code, ran the backtests, drafted charts and documents",
                           "Nothing AI produced was taken as is: tags were checked against hand tags, code by rerunning it on a frozen snapshot"]],
               ["We decided", ["The question and the promise: 'worth trying', not 'will work'", "The channel list and the 79 trait definitions",
                               "Day-7 views, one model per channel, what may be suggested", "Every rule set before seeing results: ties go to the simpler option"]],
               ["We checked", ["23 videos tagged by hand vs Gemini", "Shuffled traits and random advice as baselines",
                               "Tests only on videos newer than the training videos", "Every number reproduced from a frozen snapshot (notebook 15)"]]]
    for index, (heading, items) in enumerate(columns):
        x = 0.55 + index * 3.0
        r += box(p, f"{p}_box{index}", x, 1.1, 2.85, 2.95, LIGHT if index else "FFE5E6", None, "ROUND_RECTANGLE")
        r += text(p, f"{p}_h{index}", x + 0.15, 1.2, 2.6, 0.35, heading, size=13, color=RED if index == 0 else DARK, font=TITLE_FONT, bold=True)
        r += text(p, f"{p}_b{index}", x + 0.15, 1.6, 2.6, 2.75, "\n".join("•  " + item for item in items), size=8.5, color=BODY, space_below=6,
                  line_spacing=110)
    return r


def s_recommend(p):
    r = header(p, "06 · Value", "Use it for experiments, then prove the lift", None)
    cards = [["Use it now", "Give creators three changes to try, labeled as patterns from their own videos, not promises."],
             ["Prove it", "8-week pilot with 5 to 10 creators: alternate videos with and without one suggested change, and compare day-7 views. "
                          "That turns a pattern into a measured effect."],
             ["Improve it", "Rewrite the 23 weak trait definitions and re-tag; add likes and comments; extend to Shorts and smaller creators."]]
    for index, (heading, body) in enumerate(cards):
        r += card(p, f"{p}_c{index}", 0.55 + index * 2.98, 1.15, 2.8, 2.2, heading, body, number=f"0{index + 1}", body_size=9.5)
    r += box(p, p + "_ask", 1.4, 3.6, 7.2, 0.75, RED, None, "ROUND_RECTANGLE")
    r += text(p, p + "_ask_t", 1.55, 3.62, 6.9, 0.7, "Decision we're asking for: run the pilot. It costs little (tagging is ~$0.01 a video) "
              "and is the only way to know the size of the gain.", size=11, color=WHITE, bold=True, valign="MIDDLE", line_spacing=110)
    return r


def s_thanks(p):
    return (text(p, p + "_title", 1.0, 1.9, 8.0, 0.9, "Thank you", size=40, color=WHITE, font=TITLE_FONT, bold=True, align="CENTER")
            + text(p, p + "_sub", 1.0, 2.85, 8.0, 0.5, "Questions?", size=18, color=WHITE, align="CENTER"))


SLIDES = [
    ["fdk01", "cover", s_cover, "Open with the creator's question: what should I change in my next video? We built a tool that answers it from each creator's own "
     "past videos, and we tested it on videos the model had not seen."],
    ["fdk02", "card", s_problem, "The business problem: independent creators earn from views, but every upload is a guess. The channel itself explains about 70% "
     "of the differences in views between videos, which is why advice has to come from the creator's own videos, not from comparisons with others."],
    ["fdk03", "white", s_offer, "The offer in one line: based on your own past videos, these are the changes most worth trying. Three promises: understand, "
     "control (only things you can change), and check (how often tips like these held up). The First We Feast example is real output from the model."],
    ["fdk04", "white", s_alternatives, "Benchmark against what creators use today. Studio and SEO tools describe what happened or optimize search metadata; "
     "guides and chatbots give general tips. None ties content choices to the creator's own numbers and tests them on later videos."],
    ["fdk4b", "white", s_literature, "Literature and industry. Early views predict later popularity, which supports day-7 views as the outcome. "
     "Emotion and arousal drive sharing, which is why we tag tone and hooks. YouTube's recommender ranks by expected watch time, so length and "
     "format matter. And creators already A/B test thumbnails and titles, so suggesting one change to try fits how they work. What's missing is "
     "content advice from the creator's own videos, tested on later uploads."],
    ["fdk05", "white", s_pipeline, "Data engineering. Two jobs run every night on GitHub Actions: ingest pulls every video on the team's channel list from the "
     "YouTube API and writes today's snapshot; the tagger sends new videos to Gemini, which watches them and scores 79 traits. Everything lands in "
     "BigQuery. Reruns overwrite the same day's partition, so a missed night can be replayed. a build step turns the raw tables into one "
     "table, one row per video, that the model reads."],
    ["fdk06", "white", s_data, "The funnel. We track 15,025 videos from 53 channels; 13,680 are tagged. We keep long-form videos (3 to 30 minutes) at least "
     "7 days old, on channels with at least 25 of them: 3,594 videos from 23 channels. Everything is frozen on the December 9 snapshot."],
    ["fdk07", "white", s_features, "Every video is described by 105 features. 76 traits come from Gemini watching the video, scored 0 to 4 or yes or no; 29 "
     "come from the YouTube API. Red ones a creator can change on the next video: format, production, hooks, tone, length, upload time. Pink ones "
     "can change in principle but are a judgment call, like relatability or production quality: hard to define, hard to tag, and 'be more "
     "relatable' isn't a plan. White ones are fixed: the creator's niche, the channel's growth over time, and legal labels like made for kids. "
     "A star means the trait is concrete but Gemini disagreed with our hand tags. Advice today picks from the 42 reliably tagged ones. Every "
     "feature stays in the model so the others don't take its credit."],
    ["fdk08", "white", s_tags, "Can we trust the AI's tags? On 23 videos we tagged by hand, Gemini puts traits in about the same order as we do (rank "
     "agreement 0.69), but its exact scores match no better than scoring everything 0. So we grouped traits by agreement and only let the trusted "
     "and recalibrated ones become advice. A model 10 times more expensive was only slightly better, so we kept Flash-Lite."],
    ["fdk09", "white", s_rows, "How the data becomes one row per video. The outcome is views at day 7. For 431 videos we recorded snapshots on both sides of "
     "day 7 and read it off directly: Hot Ones Game Night had 2.64M at day 6.1 and 2.76M at day 7.2, so about 2.74M at day 7. Most videos were "
     "first seen later, because tracking started October 15: the Penélope Cruz episode was first seen at day 105, so we estimate its day 7."],
    ["fdk10", "white", s_curve, "The growth curve: how a typical long-form video's views grow with age, fitted on 175K day-to-day changes. A video has about "
     "0.56 of its day-7 views on day 1, 1.18 times by day 30, 1.44 times by day 180. To estimate day 7 we move the earliest snapshot back along the "
     "curve. Tested where day 7 was really recorded: 6 to 12% typical error from 14 to 45 days later, with no bias."],
    ["fdk11", "white", s_assumptions, "Every model rests on assumptions; here are ours and what we could check. Two matter most: number 2, nothing unmeasured "
     "moves with a trait, can't be checked without an experiment, which is why we say 'worth trying'; number 8 fails, channels are growing faster "
     "than a straight line, which is why the app never forecasts view counts."],
    ["fdk12", "white", s_ridge, "The model: one ridge regression per channel on its own videos, explaining log day-7 views from the 105 features. Ridge shrinks "
     "every slope toward zero, which we need with about 100 features and as few as 27 videos. The chart is First We Feast: doubling the length went "
     "with 11% more day-7 views. Challenge and taste test are large but can't be advice: Hot Ones already scores 4 of 4 on both."],
    ["fdk13", "white", s_backtest, "How we test. Always in time order within each channel: learn from older videos, check on newer ones, because that's how "
     "the tool is used. The newest-20% check is the closest to real use. Three periods repeats the check at three points in time. Pooled puts "
     "all the checked suggestions into one pile; three periods is three quarters of it, and its last period overlaps the newest 20%."],
    ["fdk14", "white", s_right_direction, "What 'right direction' means, step by step, for First We Feast. The model learns from the oldest 122 videos and "
     "suggests longer videos, more skit, more animation. Among the 31 newest videos, which it never saw, we check the sign of each feature's "
     "correlation with views. All three match, though skit only barely: a near-zero correlation still counts, which is why we also report the "
     "views gap on the next slide."],
    ["fdk15", "white", s_results, "Across all 23 channels: 65% right on the newest 20%, 57% over three periods, 59% pooled, against about 50% for three "
     "random changes. New videos that followed the advice more closely got 13% more views on the middle channel, against −3% for random advice. "
     "But the features explain only about 3% of view differences on the middle channel."],
    ["fdk16", "red", s_limits, "What we can't claim. These are patterns, not causes. The effects are small. Channels are growing faster than our time "
     "control assumes, so we don't forecast view counts. And our channels are large and hand-picked."],
    ["fdk17", "white", s_dashboard, "The product. Switch to the live demo: pick First We Feast, read the three suggestions, move the length slider, and "
     "point at 'How sure we are'."],
    ["fdk18", "white", s_value, "Value, as an illustration. A mid-size creator with 100K day-7 views per video and two videos a week gains $600 to $1,000 "
     "a year at a 2% lift, and $3,700 to $6,200 at the backtest's 13%. For a First We Feast-size channel it's tens of thousands. Running cost is "
     "about a cent per video. The 13% is a pattern; the pilot would measure the real number."],
    ["fdk19", "white", s_adoption, "Adoption: a weekly loop the creator owns. Plan with one change, upload, check day-7 views a week later against the last "
     "10 videos. Monitoring: the right-direction rate on new videos, the nightly runs, data freshness and cost."],
    ["fdk20", "white", s_ai, "What AI did and what we decided. Gemini tagged; Claude Code implemented. The team set the question, the traits, the outcome, "
     "the model design and the rules for choosing between options before seeing results, and verified with hand tags, baselines and time-ordered tests."],
    ["fdk21", "white", s_recommend, "Recommendation: use it now as an experiment tool, run an 8-week pilot to measure the real lift, and improve the weak "
     "trait definitions. The ask: approve the pilot."],
    ["fdk22", "red", s_thanks, "Thank you. Questions."],
]


def build(only=None):
    """Rebuild every slide (or only the ids given) in place, at its position in SLIDES."""
    existing = [s["objectId"] for s in slides.get(presentationId=DECK).execute()["slides"]]
    targets = [slide_id for slide_id, _, _, _ in SLIDES]
    remove = [oid for oid in existing if oid.startswith("fd") and (only is None or oid in only)]
    if only is None:
        remove = [oid for oid in existing if oid.startswith("fd")]
    if remove:
        slides.batchUpdate(presentationId=DECK, body={"requests": [{"deleteObject": {"objectId": oid}} for oid in remove]}).execute()
    for index, (slide_id, base, builder, notes) in enumerate(SLIDES):
        if only is not None and slide_id not in only:
            continue
        slides.batchUpdate(presentationId=DECK, body={"requests": [
            {"duplicateObject": {"objectId": BASES[base], "objectIds": {BASES[base]: slide_id}}},
            {"updateSlidesPosition": {"slideObjectIds": [slide_id], "insertionIndex": index}}]}).execute()
        slides.batchUpdate(presentationId=DECK, body={"requests": builder(slide_id)}).execute()
        set_notes(slide_id, notes)
        print("built", slide_id)
    return targets


def set_notes(slide_id, body):
    the_slide = next(s for s in slides.get(presentationId=DECK).execute()["slides"] if s["objectId"] == slide_id)
    notes_id = the_slide["slideProperties"]["notesPage"]["notesProperties"]["speakerNotesObjectId"]
    notes_shape = next((e for e in the_slide["slideProperties"]["notesPage"].get("pageElements", []) if e["objectId"] == notes_id), None)
    has_text = notes_shape is not None and any(r.get("textRun", {}).get("content", "").strip()
                                               for r in notes_shape.get("shape", {}).get("text", {}).get("textElements", []))
    requests = [{"deleteText": {"objectId": notes_id, "textRange": {"type": "ALL"}}}] if has_text else []
    requests.append({"insertText": {"objectId": notes_id, "text": body}})
    slides.batchUpdate(presentationId=DECK, body={"requests": requests}).execute()


def cleanup():
    """Delete the template's sample slides and the base slides; keep the attribution slide last (the template's license asks for it)."""
    presentation = slides.get(presentationId=DECK).execute()
    keep = [s["objectId"] for s in presentation["slides"] if s["objectId"].startswith("fd")] + [TEMPLATE_ATTRIBUTION]
    requests = [{"deleteObject": {"objectId": s["objectId"]}} for s in presentation["slides"] if s["objectId"] not in keep]
    requests.append({"updateSlidesPosition": {"slideObjectIds": [TEMPLATE_ATTRIBUTION], "insertionIndex": len(keep) - 1}})
    slides.batchUpdate(presentationId=DECK, body={"requests": requests}).execute()


if __name__ == "__main__":
    if "--cleanup" in sys.argv:
        cleanup()
    else:
        only = [arg for arg in sys.argv[1:] if arg.startswith("fd")]
        build(only or None)
