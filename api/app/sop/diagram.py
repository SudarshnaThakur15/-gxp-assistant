"""The swimlane diagram: box sizes, layout checks, and one drawing for both the preview and Word.

Division of work (docs/sop-drafting-engine.md section 18):

  measure()       here: wraps every label with the bundled font (Liberation Sans) and sizes each box,
                  so the layout engine, the SVG and the PNG agree on text width to the pixel;
  layout          the web tier: ELK orders the steps, then the steps are placed in role lanes (rows,
                  read left to right) and the connectors routed (web/src/lib/sop-layout.ts). It is
                  stored, never recomputed;
  check_layout()  here: a stored layout is accepted only if it belongs to this exact model and every
                  box sits inside its own lane without overlapping another;
  draw()          here: one list of shapes from the model and the layout, written out as SVG for the
                  preview and as PNG for the Word file, so what the reviewer saw is what is signed.

Meaning is never carried by colour alone: shape says what a node is (box, diamond, pill, double-
barred box), line style says what an edge is (solid flow, long-dash rework loop). The fills are light
so the diagram also prints legibly in black and white.
"""

import io
import math
from functools import cache
from html import escape

from PIL import Image, ImageDraw, ImageFont

from app.sop.pack import PACKS

FONTS = {"regular": PACKS / "fonts" / "LiberationSans-Regular.ttf", "bold": PACKS / "fonts" / "LiberationSans-Bold.ttf"}
FONT_FAMILY = "'Liberation Sans', Arial, Helvetica, sans-serif"
LAYOUT_SCHEMA = "gxp.layout/v2"   # lanes are rows, the procedure reads left to right

# Boxes carry the step's short label (the full instruction is in the procedure text, same number).
# Boxes are narrow because the page is short of width, not height: the lanes run across the page.
LABEL, LABEL_LH = 11, 13.5     # short step label
STEP, STEP_LH = 9.5, 12        # step number above the label
EDGE_LABEL = 9.5
TASK_W, TASK_TEXT_W = 90, 80
SUB_TEXT_W = 68                # sub-process: room for the side bars
DECISION_TEXT_W = 66
PILL_TEXT_W = 84
PAD = 6
TITLE_W, TITLE_TEXT_W = 80, 70  # the lane titles' column, at the left of every lane
LANE_TITLE, LANE_TITLE_LH = 10, 12
PHASE_LABEL, PHASE_LH = 9.5, 11.5
PRINT_MM_PER_PX = 0.27         # largest print scale: 11 px labels print at 8.4 pt
MIN_LABEL_PT = 6.0             # below this the flowchart is split across pages (and flagged, check D-04)
PT_PER_MM = 72 / 25.4

INK, MUTED, LINE = "#1c252e", "#55616d", "#2f3b47"
THEME = {
    "lane_head": "#e3e9ef", "lane_border": "#8a99a8", "lane_fill": ("#ffffff", "#f6f8fa"),
    "phase_head": "#eef2f6", "phase": "#3f4c59", "phase_rule": "#b9c3cd",
    "task": ("#e9f1fb", "#3b6a96"), "subprocess": ("#efeaf8", "#5e4b8b"),
    "decision": ("#fdf1d6", "#94660c"), "terminal": ("#e2f2e7", "#2e6b45"),
    "edge": "#3a4654", "rework": "#8a4b20",
}


@cache
def font(weight: str, size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(str(FONTS[weight]), size=max(1, round(size)))


def text_width(text: str, size: float = LABEL, weight: str = "regular") -> float:
    # measured at 100x and scaled down: sub-pixel accurate and independent of rounding at small sizes
    return font(weight, size * 100).getlength(text) / 100


def wrap(text: str, width: float, size: float = LABEL, weight: str = "regular") -> list[str]:
    lines, current = [], ""
    for word in text.split():
        trial = f"{current} {word}".strip()
        if current and text_width(trial, size, weight) > width:
            lines.append(current)
            current = word
        else:
            current = trial
    return lines + ([current] if current else [])


def measure(instance: dict) -> None:
    """Give every node its wrapped label lines and box size, every lane its title lines and the
    height they need, and every edge label its width (in place)."""
    instance["title_w"] = TITLE_W
    for lane in instance["lanes"]:
        lane["lines"] = wrap(lane["label"], TITLE_TEXT_W, LANE_TITLE, "bold")
        lane["min_h"] = len(lane["lines"]) * LANE_TITLE_LH + 12
    for n in instance["nodes"]:
        kind, step_h = n["kind"], STEP_LH if n.get("step") else 0
        label = n.get("label") or n["text"]
        if kind in ("start", "end"):
            lines = wrap(label, PILL_TEXT_W)
            w = max(max(text_width(l) for l in lines) + 26, 76)
            h = len(lines) * LABEL_LH + 14
        elif kind == "decision":
            lines = wrap(label, DECISION_TEXT_W)
            tw = max([text_width(l) for l in lines] + [text_width(n.get("step") or "", STEP, "bold")])
            th = step_h + len(lines) * LABEL_LH
            half = tw / 2 + th / 2 + 5          # a 45-degree diamond: the text block's corners sit inside
            w = h = 2 * half
        else:
            lines = wrap(label, SUB_TEXT_W if kind == "subprocess" else TASK_TEXT_W)
            w = TASK_W
            h = 2 * PAD + step_h + len(lines) * LABEL_LH
        n["lines"], n["w"], n["h"] = lines, round(w), round(h)
    for e in instance["edges"]:
        e["label_w"] = round(text_width(e["label"], EDGE_LABEL), 1) if e.get("label") else 0
    for p in instance["phases"]:
        p["label_w"] = round(text_width(f"{p['number']} {p['title']}", PHASE_LABEL, "bold"), 1)


# --- layout checks -------------------------------------------------------------------------

def _dist_to_box(px, py, b) -> float:
    """Distance from a point to the border of a box (0 when on it)."""
    inside_x, inside_y = b["x"] <= px <= b["x"] + b["w"], b["y"] <= py <= b["y"] + b["h"]
    if inside_x and inside_y:
        return min(px - b["x"], b["x"] + b["w"] - px, py - b["y"], b["y"] + b["h"] - py)
    dx = max(b["x"] - px, 0, px - b["x"] - b["w"])
    dy = max(b["y"] - py, 0, py - b["y"] - b["h"])
    return math.hypot(dx, dy)


def check_layout(instance: dict, layout: dict | None, model_sha: str) -> list[dict]:
    """Blocking problems with a stored layout. [] means it can be drawn and signed."""
    if not layout:
        return [{"code": "D-01", "where": None, "message": "The diagram has not been laid out yet."}]
    issues = []

    def flag(message, where=None):
        issues.append({"code": "D-01", "where": where, "message": message})

    if layout.get("schema") != LAYOUT_SCHEMA:
        flag("The diagram was laid out by an earlier version of the engine. Lay it out again.")
        return issues
    if layout.get("model_sha") != model_sha:
        flag("The diagram was laid out for a different version of the procedure. Lay it out again.")
        return issues
    try:
        width, height = float(layout["width"]), float(layout["height"])
        title_w = float(layout["title_w"])
        lanes = {l["id"]: l for l in layout["lanes"]}
        boxes, routes = layout["nodes"], layout["edges"]
    except (KeyError, TypeError, ValueError):
        flag("The stored layout is incomplete.")
        return issues
    for lane in instance["lanes"]:
        if lane["id"] not in lanes:
            flag(f"Lane '{lane['label']}' is missing from the layout.")
        elif lanes[lane["id"]]["h"] < lane["min_h"] - 0.5:
            flag(f"Lane '{lane['label']}' is too low for its title.")
    for n in instance["nodes"]:
        b = boxes.get(n["id"])
        where = n.get("step") or n["id"]
        if not b:
            flag("This step is missing from the layout.", where)
            continue
        if abs(b["w"] - n["w"]) > 1 or abs(b["h"] - n["h"]) > 1:
            flag("This step's box size does not match its wording.", where)
        lane = lanes.get(n["lane"])
        if lane and not (lane["y"] - 0.5 <= b["y"] and b["y"] + b["h"] <= lane["y"] + lane["h"] + 0.5
                         and b["x"] >= lane["x"] + title_w - 0.5):
            flag("This step is drawn outside its role's lane.", where)
        if b["x"] < -0.5 or b["y"] < -0.5 or b["x"] + b["w"] > width + 0.5 or b["y"] + b["h"] > height + 0.5:
            flag("This step is drawn outside the diagram.", where)
    placed = [(n, boxes[n["id"]]) for n in instance["nodes"] if n["id"] in boxes]
    for i, (a, ba) in enumerate(placed):
        for b, bb in placed[i + 1:]:
            if (min(ba["x"] + ba["w"], bb["x"] + bb["w"]) - max(ba["x"], bb["x"]) > 1
                    and min(ba["y"] + ba["h"], bb["y"] + bb["h"]) - max(ba["y"], bb["y"]) > 1):
                flag(f"Steps {a.get('step') or a['id']} and {b.get('step') or b['id']} overlap.")
    for e in instance["edges"]:
        r = routes.get(e["id"])
        pts = (r or {}).get("points") or []
        if len(pts) < 2:
            flag(f"Connector {e['id']} has no route.")
            continue
        if any(not all(map(math.isfinite, p)) for p in pts):
            flag(f"Connector {e['id']} has an invalid point.")
            continue
        if e["from"] in boxes and _dist_to_box(*pts[0], boxes[e["from"]]) > 2:
            flag(f"Connector {e['id']} does not start at its step.")
        if e["to"] in boxes and _dist_to_box(*pts[-1], boxes[e["to"]]) > 2:
            flag(f"Connector {e['id']} does not end at its step.")
        if any(abs(p[0] - q[0]) > 0.5 and abs(p[1] - q[1]) > 0.5 for p, q in zip(pts, pts[1:])):
            flag(f"Connector {e['id']} is not drawn with straight horizontal and vertical lines.")
        if e.get("label") and not (r or {}).get("label"):
            flag(f"Connector {e['id']} has no place for its label.")
    labels = [(e, routes[e["id"]]["label"]) for e in instance["edges"]
              if e.get("label") and isinstance(routes.get(e["id"]), dict) and routes[e["id"]].get("label")]
    for e, lb in labels:
        for n, b in placed:
            if _overlap(lb, b):
                flag(f"The label of connector {e['id']} covers step {n.get('step') or n['id']}.")
    for i, (e, la) in enumerate(labels):
        for f, lb in labels[i + 1:]:
            if _overlap(la, lb):
                flag(f"The labels of connectors {e['id']} and {f['id']} overlap.")
    return issues


def _overlap(a: dict, b: dict) -> bool:
    """Two boxes share more than a hairline."""
    return (min(a["x"] + a["w"], b["x"] + b["w"]) - max(a["x"], b["x"]) > 1
            and min(a["y"] + a["h"], b["y"] + b["h"]) - max(a["y"], b["y"]) > 1)


# --- drawing: one shape list, two encoders ---------------------------------------------------

def _rounded(points: list, r: float = 5, steps: int = 4) -> list:
    """Replace each corner of an orthogonal polyline by a small arc (same geometry in SVG and PNG)."""
    if len(points) < 3:
        return [tuple(p) for p in points]
    out = [tuple(points[0])]
    for prev, cur, nxt in zip(points, points[1:], points[2:]):
        d1, d2 = math.dist(prev, cur), math.dist(cur, nxt)
        rr = min(r, d1 / 2, d2 / 2)
        if rr < 1:
            out.append(tuple(cur))
            continue
        a = (cur[0] + (prev[0] - cur[0]) * rr / d1, cur[1] + (prev[1] - cur[1]) * rr / d1)
        b = (cur[0] + (nxt[0] - cur[0]) * rr / d2, cur[1] + (nxt[1] - cur[1]) * rr / d2)
        for i in range(steps + 1):  # quadratic Bezier with the corner as control point
            t = i / steps
            out.append(((1 - t) ** 2 * a[0] + 2 * (1 - t) * t * cur[0] + t * t * b[0],
                        (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * cur[1] + t * t * b[1]))
    out.append(tuple(points[-1]))
    return out


def _text(x, y_top, lines, size, weight="regular", fill=INK, anchor="middle", lh=None) -> dict:
    ascent, _ = font(weight, size * 100).getmetrics()
    return {"t": "text", "x": x, "y": y_top + ascent / 100, "lh": lh or size * 1.25, "lines": lines,
            "size": size, "weight": weight, "fill": fill, "anchor": anchor}


def _fill(kind: str) -> tuple[str, str]:
    if kind in ("start", "end"):
        return THEME["terminal"]
    return THEME.get(kind, THEME["task"])


def draw(instance: dict, layout: dict, title: str) -> dict:
    shapes: list[dict] = []
    width, height = layout["width"], layout["height"]
    title_w, phase_h = layout["title_w"], layout["phase_h"]
    shapes.append({"t": "rect", "x": 0, "y": 0, "w": width, "h": height, "fill": "#ffffff"})
    lanes = layout["lanes"]
    top, bottom = lanes[0]["y"], lanes[-1]["y"] + lanes[-1]["h"]
    left, right = lanes[0]["x"], lanes[0]["x"] + lanes[0]["w"]

    # phases: a header cell over each band of columns
    shapes.append({"t": "rect", "x": left, "y": top - phase_h, "w": title_w, "h": phase_h,
                   "fill": THEME["phase_head"], "stroke": THEME["lane_border"], "sw": 0.8})
    for phase in layout["phases"]:
        shapes.append({"t": "rect", "x": phase["x"], "y": top - phase_h, "w": phase["w"], "h": phase_h,
                       "fill": THEME["phase_head"], "stroke": THEME["lane_border"], "sw": 0.8})
        lines = wrap(phase["label"], phase["w"] - 8, PHASE_LABEL, "bold")[:2]
        shapes.append(_text(phase["x"] + phase["w"] / 2, top - phase_h + (phase_h - len(lines) * PHASE_LH) / 2,
                            lines, PHASE_LABEL, "bold", THEME["phase"], lh=PHASE_LH))
    # lanes: one row per role, its title at the left
    titles = {l["id"]: l["lines"] for l in instance["lanes"]}
    for i, lane in enumerate(lanes):
        shapes.append({"t": "rect", "x": lane["x"], "y": lane["y"], "w": lane["w"], "h": lane["h"],
                       "fill": THEME["lane_fill"][i % 2], "stroke": THEME["lane_border"], "sw": 0.8})
        shapes.append({"t": "rect", "x": lane["x"], "y": lane["y"], "w": title_w, "h": lane["h"],
                       "fill": THEME["lane_head"], "stroke": THEME["lane_border"], "sw": 0.8})
        lines = titles.get(lane["id"], [lane["id"]])
        shapes.append(_text(lane["x"] + title_w / 2, lane["y"] + (lane["h"] - len(lines) * LANE_TITLE_LH) / 2,
                            lines, LANE_TITLE, "bold", lh=LANE_TITLE_LH))
    for phase in layout["phases"][1:]:   # a dashed rule where each phase starts
        shapes.append({"t": "line", "points": [(phase["x"], top), (phase["x"], bottom)],
                       "stroke": THEME["phase_rule"], "sw": 0.9, "dash": (4, 3)})
    shapes.append({"t": "rect", "x": left, "y": top - phase_h, "w": right - left, "h": bottom - top + phase_h,
                   "fill": None, "stroke": THEME["lane_border"], "sw": 1.0})

    labels: list[dict] = []   # drawn after every line, so no line runs over a label
    for e in instance["edges"]:
        route = layout["edges"].get(e["id"])
        if not route:
            continue
        pts = _rounded(route["points"])
        rework = e["kind"] == "rework"
        colour = THEME["rework"] if rework else THEME["edge"]
        shapes.append({"t": "line", "points": pts, "stroke": colour, "sw": 1.2, "dash": (6, 3.5) if rework else None})
        (x1, y1), (x2, y2) = pts[-2], pts[-1]
        angle = math.atan2(y2 - y1, x2 - x1)
        tip = [(x2, y2), (x2 - 7.5 * math.cos(angle) + 3.4 * math.sin(angle), y2 - 7.5 * math.sin(angle) - 3.4 * math.cos(angle)),
               (x2 - 7.5 * math.cos(angle) - 3.4 * math.sin(angle), y2 - 7.5 * math.sin(angle) + 3.4 * math.cos(angle))]
        shapes.append({"t": "poly", "points": tip, "fill": colour, "stroke": colour, "sw": 0.5})
        box = route.get("label")
        if e.get("label") and box:
            labels.append({"t": "rect", "x": box["x"], "y": box["y"], "w": box["w"], "h": box["h"], "fill": "#ffffff",
                           "opacity": 0.94})
            labels.append(_text(box["x"] + box["w"] / 2, box["y"] + (box["h"] - EDGE_LABEL * 1.2) / 2 + 0.5,
                                [e["label"]], EDGE_LABEL, "regular", colour if rework else INK))
    shapes += labels
    for n in instance["nodes"]:
        b = layout["nodes"][n["id"]]
        x, y, w, h = b["x"], b["y"], b["w"], b["h"]
        cx = x + w / 2
        fill, stroke = _fill(n["kind"])
        if n["kind"] in ("start", "end"):
            shapes.append({"t": "rect", "x": x, "y": y, "w": w, "h": h, "rx": h / 2, "fill": fill,
                           "stroke": stroke, "sw": 2.2 if n["kind"] == "end" else 1.2})
            shapes.append(_text(cx, y + (h - len(n["lines"]) * LABEL_LH) / 2, n["lines"], LABEL, lh=LABEL_LH))
            continue
        if n["kind"] == "decision":
            shapes.append({"t": "poly", "points": [(cx, y), (x + w, y + h / 2), (cx, y + h), (x, y + h / 2)],
                           "fill": fill, "stroke": stroke, "sw": 1.2})
            block = (STEP_LH if n["step"] else 0) + len(n["lines"]) * LABEL_LH
            text_top = y + (h - block) / 2
        else:
            shapes.append({"t": "rect", "x": x, "y": y, "w": w, "h": h, "rx": 4, "fill": fill,
                           "stroke": stroke, "sw": 1.2})
            if n["kind"] == "subprocess":
                for bx in (x + 7, x + w - 7):
                    shapes.append({"t": "line", "points": [(bx, y), (bx, y + h)], "stroke": stroke, "sw": 1.0})
            text_top = y + PAD
        if n["step"]:
            shapes.append(_text(cx, text_top, [n["step"]], STEP, "bold", MUTED, lh=STEP_LH))
            text_top += STEP_LH
        shapes.append(_text(cx, text_top, n["lines"], LABEL, lh=LABEL_LH))
    return {"width": width, "height": height, "title": title, "shapes": shapes}


def to_svg(drawing: dict) -> str:
    w, h = drawing["width"], drawing["height"]
    out = [(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w:.0f} {h:.0f}" width="{w:.0f}" height="{h:.0f}" '
            f'font-family="{escape(FONT_FAMILY)}" role="img" aria-label="{escape(drawing["title"])}">'),
           f"<title>{escape(drawing['title'])}</title>"]
    for s in drawing["shapes"]:
        if s["t"] == "rect":
            attrs = f'x="{s["x"]:.1f}" y="{s["y"]:.1f}" width="{s["w"]:.1f}" height="{s["h"]:.1f}"'
            if s.get("rx"):
                attrs += f' rx="{s["rx"]:.1f}"'
            out.append(f'<rect {attrs}{_paint(s)}/>')
        elif s["t"] == "poly":
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in s["points"])
            out.append(f'<polygon points="{pts}"{_paint(s)}/>')
        elif s["t"] == "line":
            pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in s["points"])
            dash = f' stroke-dasharray="{s["dash"][0]} {s["dash"][1]}"' if s.get("dash") else ""
            out.append(f'<polyline points="{pts}" fill="none" stroke="{s["stroke"]}" stroke-width="{s["sw"]}"{dash}/>')
        elif s["t"] == "text":
            anchor = s["anchor"] if s["anchor"] in ("middle", "end") else "start"
            weight = ' font-weight="700"' if s["weight"] == "bold" else ""
            for i, line in enumerate(s["lines"]):
                out.append(f'<text x="{s["x"]:.1f}" y="{s["y"] + i * s["lh"]:.1f}" font-size="{s["size"]}" '
                           f'text-anchor="{anchor}" fill="{s["fill"]}"{weight}>{escape(line)}</text>')
    out.append("</svg>")
    return "\n".join(out)


def _paint(s: dict) -> str:
    paint = f' fill="{s.get("fill") or "none"}"'
    if s.get("opacity"):
        paint += f' fill-opacity="{s["opacity"]}"'
    if s.get("stroke"):
        paint += f' stroke="{s["stroke"]}" stroke-width="{s["sw"]}"'
    return paint


def to_png(drawing: dict, scale: float = 1.5, supersample: int = 2) -> bytes:
    """The whole drawing as one PNG (tests and previews). Drawn at a multiple of the final size and
    scaled down, so diagonal lines are smooth."""
    image = _raster(drawing, scale, 0, drawing["width"], supersample)
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True, dpi=(round(96 * scale),) * 2)
    return buf.getvalue()


def _paint_shapes(pen: ImageDraw.ImageDraw, shapes: list[dict], k: float, dx: float) -> None:
    for s in shapes:
        if s["t"] == "rect":
            box = [s["x"] * k - dx, s["y"] * k, (s["x"] + s["w"]) * k - dx, (s["y"] + s["h"]) * k]
            width = max(1, round(s.get("sw", 0) * k)) if s.get("stroke") else 0
            pen.rounded_rectangle(box, radius=(s.get("rx") or 0) * k, fill=s.get("fill"),
                                  outline=s.get("stroke"), width=width)
        elif s["t"] == "poly":
            pen.polygon([(x * k - dx, y * k) for x, y in s["points"]], fill=s.get("fill"), outline=s.get("stroke"),
                        width=max(1, round(s.get("sw", 1) * k)))
        elif s["t"] == "line":
            pts = [(x * k - dx, y * k) for x, y in s["points"]]
            width = max(1, round(s["sw"] * k))
            for chunk in (_dashes(pts, s["dash"][0] * k, s["dash"][1] * k) if s.get("dash") else [pts]):
                pen.line(chunk, fill=s["stroke"], width=width, joint="curve")
        elif s["t"] == "text":
            f = font(s["weight"], s["size"] * k)
            anchor = {"middle": "ms", "end": "rs"}.get(s["anchor"], "ls")
            for i, line in enumerate(s["lines"]):
                pen.text((s["x"] * k - dx, (s["y"] + i * s["lh"]) * k), line, font=f, fill=s["fill"], anchor=anchor)


# --- printing ----------------------------------------------------------------------------------

def print_scale(drawing: dict, page_w_mm: float, page_h_mm: float) -> tuple[float, bool]:
    """Millimetres per diagram pixel on paper, and whether the flowchart fits one page. One page
    whenever its labels stay legible (MIN_LABEL_PT); otherwise as tall as the page allows and cut
    into several pages across."""
    whole = min(PRINT_MM_PER_PX, page_w_mm / drawing["width"], page_h_mm / drawing["height"])
    if LABEL * whole * PT_PER_MM >= MIN_LABEL_PT - 0.05:
        return whole, True
    return min(PRINT_MM_PER_PX, page_h_mm / drawing["height"]), False


def _cuts(drawing: dict, layout: dict, m: float, page_w_mm: float) -> tuple[float, list[float]]:
    """Where a flowchart too wide for one page is cut: between columns, as evenly as possible, at a
    phase boundary when one is close to the aim. Returns the lane-title band's width and the cuts."""
    band = layout["lanes"][0]["x"] + layout["title_w"]    # the lane titles, repeated on every page
    room = page_w_mm / m - band - 4
    boxes = list(layout["nodes"].values()) + [r["label"] for r in layout["edges"].values() if r.get("label")]

    def safe(x):
        return all(not (b["x"] - 4 < x < b["x"] + b["w"] + 4) for b in boxes)

    phase_cuts = [p["x"] for p in layout["phases"][1:]]
    cuts, x0, end = [], band, drawing["width"]
    while end - x0 > room:
        pages_left = math.ceil((end - x0) / room)
        limit = x0 + room
        lowest = max(x0 + 40, end - (pages_left - 1) * room)   # the rest must still fit
        aim = min(limit, max(lowest, x0 + (end - x0) / pages_left))
        near = [x for x in phase_cuts if max(lowest, aim - 0.15 * room) <= x <= limit and safe(x)]
        if near:
            x = min(near, key=lambda c: abs(c - aim))
        else:
            ok = [c for c in range(int(lowest), int(limit) + 1, 2) if safe(c)] or \
                [c for c in range(int(x0) + 40, int(limit) + 1, 2) if safe(c)]
            x = min(ok, key=lambda c: abs(c - aim)) if ok else limit
        cuts.append(x)
        x0 = x
    return band, cuts


def print_plan(drawing: dict, layout: dict, page_w_mm: float, page_h_mm: float) -> tuple[float, int]:
    """The printed label size (pt) and the number of pages the flowchart takes."""
    m, whole = print_scale(drawing, page_w_mm, page_h_mm)
    pages = 1 if whole else len(_cuts(drawing, layout, m, page_w_mm)[1]) + 1
    return round(LABEL * m * PT_PER_MM, 1), pages


def print_pages(drawing: dict, layout: dict, *, page_w_mm: float, page_h_mm: float,
                dpi: int = 200) -> list[tuple[bytes, float, float]]:
    """The flowchart for Word: one landscape page when it fits legibly, otherwise cut between columns
    into pages that each repeat the lane titles. Returns (png, width_mm, height_mm) per page."""
    m, whole = print_scale(drawing, page_w_mm, page_h_mm)
    k = dpi / 25.4 * m                                    # output pixels per diagram pixel
    if whole:
        return [_png(_raster(drawing, k, 0, drawing["width"]), dpi, m, k)]
    band, cuts = _cuts(drawing, layout, m, page_w_mm)
    slices = list(zip([band, *cuts], [*cuts, drawing["width"]]))
    titles = _raster(drawing, k, 0, band)
    pages = []
    for i, (a, b) in enumerate(slices):
        body = _raster(drawing, k, a, b)
        note_h = round(12 * k)
        page = Image.new("RGB", (titles.width + body.width, titles.height + note_h), "#ffffff")
        page.paste(titles, (0, 0))
        page.paste(body, (titles.width, 0))
        pen = ImageDraw.Draw(page)
        f = font("regular", 8.5 * k)
        note = ("Continued from the previous page. " if i else "") + \
            (f"Continued on page {i + 2} of the flowchart." if i < len(slices) - 1 else "")
        pen.text((page.width - 4 * k, page.height - 2 * k), note.strip(), font=f, fill=MUTED, anchor="rs")
        pages.append(_png(page, dpi, m, k))
    return pages


def _png(image: Image.Image, dpi: int, m: float, k: float) -> tuple[bytes, float, float]:
    buf = io.BytesIO()
    image.save(buf, format="PNG", optimize=True, dpi=(dpi, dpi))
    return buf.getvalue(), image.width / k * m, image.height / k * m


def _raster(drawing: dict, k: float, left: float, right: float, supersample: int = 2) -> Image.Image:
    """Draw the band [left, right) of the drawing at k output pixels per diagram pixel."""
    s = k * supersample
    image = Image.new("RGB", (round((right - left) * s), round(drawing["height"] * s)), "#ffffff")
    _paint_shapes(ImageDraw.Draw(image), drawing["shapes"], s, left * s)
    return image.resize((round((right - left) * k), round(drawing["height"] * k)), Image.LANCZOS)


def _dashes(points: list, on: float, off: float) -> list[list]:
    """Split a polyline into dash chunks (each chunk itself a polyline)."""
    chunks, current, drawing_on, left = [], [points[0]], True, on
    for a, b in zip(points, points[1:]):
        seg = math.dist(a, b)
        pos = 0.0
        while seg - pos > left:
            pos += left
            t = pos / seg
            p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
            if drawing_on:
                current.append(p)
                chunks.append(current)
            current = [p]
            drawing_on = not drawing_on
            left = on if drawing_on else off
        left -= seg - pos
        if drawing_on:
            current.append(b)
        else:
            current = [b]
    if drawing_on and len(current) > 1:
        chunks.append(current)
    return chunks
