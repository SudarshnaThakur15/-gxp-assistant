// Swimlane layout for SOP procedure diagrams, read left to right: ELK orders the steps; lanes,
// columns and connectors are ours.
//
// ELK Layered has no swimlanes (its maintainers confirm it: kieler/elkjs#327), so the layout runs in
// three stages (docs/sop-drafting-engine.md section 18.3):
//   A  ELK Layered on the flat graph, left to right, partitioned by phase and keeping model order:
//      gives the order in which the steps are placed.
//   B  each role is a lane (a row) and each step takes the leftmost free column of its lane that the
//      flow allows. Two kinds of sharing keep the chart narrow enough for a landscape page: a hand-over
//      to another role drops straight down (or up) within one column when the lanes in between are
//      free, and a short run of steps of one role may stack in one column. Several variants are laid
//      out and the one that prints largest on the page is kept. Phases become bands of columns.
//   C  connectors are routed orthogonally: vertical runs only in the gaps between columns, long
//      horizontal runs only in the channels above and below a lane's boxes, each on its own track.
// Same input, same output: ELK is deterministic and so is everything after it. The API checks the
// result (every box inside its lane, no overlaps, every connector attached) before drawing it.
//
// Runs on the server (Next.js) and from the command line (scripts/sop-layout.mjs) with plain Node.

import ELK from "elkjs/lib/elk.bundled.js";

export type ProcNode = { id: string; kind: string; lane: string; phase: string; step: string | null; label?: string; w: number; h: number };
export type ProcEdge = { id: string; from: string; to: string; kind: string; label: string | null; label_w?: number };
export type ProcModel = {
  model_sha: string;
  title_w?: number;                // the lane titles' column, from the API (titles wrapped with the print font)
  page?: { w: number; h: number }; // printable area for the flowchart, in mm, from the API
  lanes: { id: string; label: string; min_h?: number }[];
  phases: { id: string; title: string; number: string; label_w?: number }[];
  nodes: ProcNode[];
  edges: ProcEdge[];
};
export type Box = { x: number; y: number; w: number; h: number };
export type Point = [number, number];
export type Route = { points: Point[]; label?: Box };
export type Layout = {
  schema: "gxp.layout/v2";
  model_sha: string;
  engine: { name: "elkjs"; version: string; method: string };
  width: number;
  height: number;
  title_w: number;
  phase_h: number;
  lanes: (Box & { id: string })[];
  phases: (Box & { id: string; label: string })[];
  nodes: Record<string, Box>;
  edges: Record<string, Route>;
  metrics: { columns: number; stack: number; drops: boolean; print_mm_per_px: number; crossings: number; bends: number };
};

export const ELK_VERSION = "0.11.1";
const METHOD = "elk-layered+lanes-lr/2";   // 2: outcomes of a decision never share a corner or a label place
const MARGIN = 6;
const TITLE_W = 80;      // fallback; the API sends title_w
const PHASE_H = [20, 31]; // phase titles: one or two lines of 9.5 px bold
const GAP = 20;          // between columns: vertical runs use it
const EDGE_GAP = 10;     // before the first column and after the last, when no connector runs there
const TRACK = 6;
const STACK_GAP = 16;    // between steps stacked in one column of a lane: room for the arrow
const CHANNEL = 8;       // above and below a lane's boxes: long horizontal runs use it
const LABEL_H = 13;      // connector label box (9.5 px text)
const PAGE = { w: 273, h: 158 };
const VARIANTS = [{ stack: 1, drops: true }, { stack: 2, drops: true }, { stack: 3, drops: true }, { stack: 2, drops: false }];

type Side = "left" | "right" | "top" | "bottom";
type Spot = { li: number; col: number };
type Grid = {
  spot: Map<string, Spot>;
  cells: Map<string, string[]>;    // "lane:col" -> steps, top to bottom
  reserved: Set<string>;           // cells a straight drop passes through
  links: Set<string>;              // connectors drawn straight down or up within one column
  used: Map<string, Set<Side>>;    // sides taken by those connectors
  cols: number;
};
type Run = { lo: number; hi: number; track?: number };
type Plan = { edge: ProcEdge; build: (g: Geo) => Point[] };
type Geo = {
  gapX: (gap: number, run: Run) => number;
  chY: (li: number, side: "top" | "bottom", run: Run) => number;
  port: (id: string, side: Side, edge: string) => Point;
};

const round = (v: number) => Math.round(v * 2) / 2;
const cellKey = (li: number, col: number) => `${li}:${col}`;

export async function layoutProcedure(model: ProcModel): Promise<Layout> {
  const order = await elkOrder(model);
  const page = model.page ?? PAGE;
  const candidates = VARIANTS.map((v) => {
    const layout = arrange(model, place(model, order, v.stack, v.drops));
    const scale = Math.min(page.w / layout.width, page.h / layout.height);
    layout.metrics = { ...layout.metrics, stack: v.stack, drops: v.drops, print_mm_per_px: Math.round(scale * 10000) / 10000 };
    return { layout, scale, v };
  });
  // the largest print wins; a variant within 3% of it that stacks less or crosses less is preferred
  const best = Math.max(...candidates.map((c) => c.scale));
  const near = candidates.filter((c) => c.scale >= best * 0.97);
  near.sort((a, b) => a.layout.metrics.crossings - b.layout.metrics.crossings || a.v.stack - b.v.stack || b.scale - a.scale);
  return near[0].layout;
}

// --- stage A: ELK orders the steps -------------------------------------------------------------

async function elkOrder(model: ProcModel): Promise<string[]> {
  const phaseIndex = new Map(model.phases.map((p, i) => [p.id, i]));
  const index = new Map(model.nodes.map((n, i) => [n.id, i]));
  const elk = new ELK();
  const result = await elk.layout({
    id: "procedure",
    layoutOptions: {
      "elk.algorithm": "layered",
      "elk.direction": "RIGHT",
      "elk.layered.considerModelOrder.strategy": "NODES_AND_EDGES",
      "elk.partitioning.activate": "true",
      "elk.separateConnectedComponents": "false",
      "elk.spacing.nodeNode": "20",
      "elk.layered.spacing.nodeNodeBetweenLayers": "20",
    },
    children: model.nodes.map((n) => ({
      id: n.id, width: n.w, height: n.h,
      layoutOptions: { "elk.partitioning.partition": String(phaseIndex.get(n.phase) ?? 0) },
    })),
    edges: model.edges.filter((e) => e.kind !== "rework").map((e) => ({ id: e.id, sources: [e.from], targets: [e.to] })),
  });
  const pos = new Map((result.children ?? []).map((c) => [c.id, { x: c.x ?? 0, y: c.y ?? 0, w: c.width ?? 0 }]));
  // layers: ELK's layers are vertical bands that never overlap
  const byX = [...model.nodes].sort((a, b) => pos.get(a.id)!.x - pos.get(b.id)!.x || index.get(a.id)! - index.get(b.id)!);
  const layer = new Map<string, number>();
  let k = -1;
  let bandEnd = -Infinity;
  for (const n of byX) {
    const p = pos.get(n.id)!;
    if (p.x >= bandEnd - 0.5) { k += 1; bandEnd = p.x + p.w; } else bandEnd = Math.max(bandEnd, p.x + p.w);
    layer.set(n.id, k);
  }
  return [...model.nodes].sort((a, b) =>
    (phaseIndex.get(a.phase) ?? 0) - (phaseIndex.get(b.phase) ?? 0) || layer.get(a.id)! - layer.get(b.id)!
    || pos.get(a.id)!.y - pos.get(b.id)!.y || index.get(a.id)! - index.get(b.id)!).map((n) => n.id);
}

// --- stage B: lanes and columns -------------------------------------------------------------------

function place(model: ProcModel, order: string[], stack: number, drops: boolean): Grid {
  const byId = new Map(model.nodes.map((n) => [n.id, n]));
  const laneOf = (id: string) => model.lanes.findIndex((l) => l.id === byId.get(id)!.lane);
  const phaseOf = (id: string) => Math.max(0, model.phases.findIndex((p) => p.id === byId.get(id)!.phase));
  const forward = model.edges.filter((e) => e.kind !== "rework");
  const outs = (id: string) => forward.filter((e) => e.from === id);
  const g: Grid = { spot: new Map(), cells: new Map(), reserved: new Set(), links: new Set(), used: new Map(), cols: 0 };
  const cell = (li: number, col: number) => g.cells.get(cellKey(li, col)) ?? [];
  const free = (li: number, col: number) => cell(li, col).length === 0 && !g.reserved.has(cellKey(li, col));
  const used = (id: string) => g.used.get(id) ?? g.used.set(id, new Set()).get(id)!;
  const phaseEnd = new Map<number, number>();

  for (const id of order) {
    const n = byId.get(id)!;
    const li = laneOf(id);
    const ph = phaseOf(id);
    let lo = 0;
    for (const [k, last] of phaseEnd) if (k < ph) lo = Math.max(lo, last + 1);
    const preds = forward.filter((e) => e.to === id && g.spot.has(e.from));
    const top = preds.length ? Math.max(...preds.map((e) => g.spot.get(e.from)!.col)) : -1;
    let col = -1;
    let link: { edge: ProcEdge; stacked: boolean } | null = null;

    if (top >= lo) {
      const at = preds.filter((e) => g.spot.get(e.from)!.col === top);
      if (at.length === 1) {
        const e = at[0];
        const p = g.spot.get(e.from)!;
        const pn = byId.get(e.from)!;
        const here = cell(p.li, p.col);
        if (p.li === li) {
          // a short run of one role's steps stacks in one column (a decision only ends a stack, with its end point)
          const ok = stack >= 2 && here.length < stack && here.at(-1) === pn.id && pn.phase === n.phase
            && !used(pn.id).has("bottom") && n.kind !== "start" && n.kind !== "decision" && pn.kind !== "end"
            && outs(pn.id).length === 1 && (pn.kind !== "decision" || n.kind === "end");
          if (ok) { col = top; link = { edge: e, stacked: true }; }
        } else if (drops) {
          // a hand-over to another role drops straight into the same column
          const down = li > p.li;
          const between = [];
          for (let l = Math.min(li, p.li) + 1; l < Math.max(li, p.li); l++) between.push(l);
          const lanesOf = (ids: ProcEdge[]) => ids.map((o) => laneOf(o.to));
          const ok = pn.phase === n.phase && free(li, p.col) && between.every((l) => free(l, p.col))
            && (down ? here.at(-1) === pn.id : here[0] === pn.id) && !used(pn.id).has(down ? "bottom" : "top")
            && n.kind !== "start" && pn.kind !== "end"
            // a decision entered from above cannot also leave upwards (and from below, downwards)
            && (n.kind !== "decision" || !lanesOf(outs(id)).some((t) => (down ? t < li : t > li)))
            && (pn.kind !== "decision" || lanesOf(outs(pn.id)).filter((t) => (down ? t > p.li : t < p.li)).length === 1);
          if (ok) {
            col = top;
            link = { edge: e, stacked: false };
            for (const l of between) g.reserved.add(cellKey(l, col));
          }
        }
      }
    }
    if (col < 0) {
      col = Math.max(lo, top + 1);
      while (!free(li, col)) col++;
    }
    g.spot.set(id, { li, col });
    g.cells.set(cellKey(li, col), [...cell(li, col), id]);
    g.cols = Math.max(g.cols, col + 1);
    phaseEnd.set(ph, Math.max(phaseEnd.get(ph) ?? -1, col));
    if (link) {
      const p = g.spot.get(link.edge.from)!;
      const down = link.stacked || li > p.li;
      used(link.edge.from).add(down ? "bottom" : "top");
      used(id).add(down ? "top" : "bottom");
      g.links.add(link.edge.id);
    }
  }
  return g;
}

// --- stage C: sizes, connectors, coordinates --------------------------------------------------------

function arrange(model: ProcModel, g: Grid): Layout {
  const byId = new Map(model.nodes.map((n) => [n.id, n]));
  const L = model.lanes.length;
  const C = g.cols;
  const titleW = model.title_w ?? TITLE_W;

  // column widths, and each lane's box area with every step's offset inside it
  const colW = Array.from({ length: C }, (_, c) => Math.max(40, ...model.nodes.filter((n) => g.spot.get(n.id)!.col === c).map((n) => n.w)));
  const stackH = (ids: string[]) => ids.reduce((s, id) => s + byId.get(id)!.h, 0) + (ids.length - 1) * STACK_GAP;
  const areaH = model.lanes.map((lane, li) => {
    const stacks = [...g.cells.entries()].filter(([k]) => Number(k.split(":")[0]) === li).map(([, ids]) => stackH(ids));
    return Math.max(24, ...stacks, (lane.min_h ?? 0) - 2 * CHANNEL);
  });
  const rel = new Map<string, number>();   // top of each box, from the top of its lane's box area
  for (const [k, ids] of g.cells) {
    const li = Number(k.split(":")[0]);
    let y = (areaH[li] - stackH(ids)) / 2;
    for (const id of ids) { rel.set(id, y); y += byId.get(id)!.h + STACK_GAP; }
  }

  // approximate coordinates (minimum gaps and channels) for ordering ports and runs; the real ones
  // only stretch the gaps and channels, so the order is the same
  const approxColX = [] as number[];
  let ax = EDGE_GAP;
  for (let c = 0; c < C; c++) { approxColX.push(ax); ax += colW[c] + GAP; }
  const approxGap = (gap: number) => (gap === 0 ? EDGE_GAP / 2 : approxColX[gap - 1] + colW[gap - 1] + GAP / 2);
  const approxCentre = (c: number) => approxColX[c] + colW[c] / 2;
  const laneBase: number[] = [];
  let ay = 0;
  for (let li = 0; li < L; li++) { laneBase.push(ay); ay += areaH[li] + 2 * CHANNEL; }
  const approxY = (li: number, r: number) => laneBase[li] + CHANNEL + r;
  const approxCh = (li: number, side: "top" | "bottom") => (side === "top" ? laneBase[li] + CHANNEL / 2 : laneBase[li] + CHANNEL + areaH[li] + CHANNEL / 2);
  const centreY = (id: string) => approxY(g.spot.get(id)!.li, rel.get(id)! + byId.get(id)!.h / 2);

  const spot = (id: string) => g.spot.get(id)!;
  const isLink = (e: ProcEdge) => g.links.has(e.id);
  const forwardRight = (e: ProcEdge) => e.kind !== "rework" && !isLink(e) && spot(e.to).col > spot(e.from).col;

  // --- which side of each box every connector uses --------------------------------------------
  const taken = new Map<string, Set<Side>>(model.nodes.map((n) => [n.id, new Set(g.used.get(n.id) ?? [])]));
  const exitSide = new Map<string, Side>();
  const entrySide = new Map<string, Side>();
  for (const e of model.edges) {
    if (isLink(e)) {
      const a = spot(e.from), b = spot(e.to);
      const down = b.li > a.li || (b.li === a.li && rel.get(e.to)! > rel.get(e.from)!);
      exitSide.set(e.id, down ? "bottom" : "top");
      entrySide.set(e.id, down ? "top" : "bottom");
    } else if (forwardRight(e)) {
      entrySide.set(e.id, "left");
      if (byId.get(e.to)!.kind === "decision") taken.get(e.to)!.add("left");
    }
  }
  const vertical = (from: string, to: string): "up" | "down" | "level" =>
    spot(to).li < spot(from).li ? "up" : spot(to).li > spot(from).li ? "down" : "level";
  // room for an outcome label above a decision's right corner: its own column's margin, the gap, and
  // the next column too where nothing in this lane reaches the label's height
  const roomRight = (id: string) => {
    const s = spot(id), n = byId.get(id)!;
    const own = (colW[s.col] - n.w) / 2;
    if (s.col + 1 >= C) return own + EDGE_GAP;
    const mid = rel.get(id)! + n.h / 2;
    const next = g.cells.get(cellKey(s.li, s.col + 1)) ?? [];
    const hit = next.some((o) => rel.get(o)! < mid - 1 && rel.get(o)! + byId.get(o)!.h > mid - 3 - LABEL_H);
    if (hit) return own + GAP;
    return own + GAP + (g.reserved.has(cellKey(s.li, s.col + 1)) || !next.length ? colW[s.col + 1] / 2 - 6 : colW[s.col + 1] - 4);
  };
  const fitsRight = (e: ProcEdge) => !e.label_w || e.label_w + 11 <= roomRight(e.from);
  // decisions: four corners, one outgoing connector each, so two outcomes never share a corner (and
  // their labels never share a place); the forward ones choose first, the nearest step first, so the
  // outcome that leads to the next step keeps the straight line and one that skips ahead goes round
  for (const n of model.nodes.filter((x) => x.kind === "decision")) {
    const mine = model.edges.filter((e) => e.from === n.id && !isLink(e));
    const options = (e: ProcEdge): Side[] => {
      const dir = vertical(e.from, e.to);
      if (forwardRight(e)) return dir === "up" ? ["top", "right"] : dir === "down" ? ["bottom", "right"] : ["right", "top", "bottom"];
      const rest: Side[] = fitsRight(e) ? ["right"] : [];
      const order: Side[] = dir === "up" ? ["top", ...rest, "bottom"] : dir === "down" ? ["bottom", ...rest, "top"] : ["top", "bottom", ...rest];
      const all: Side[] = [...order, "right"];
      return all.filter((side, i) => all.indexOf(side) === i);
    };
    const reach = (e: ProcEdge) => (forwardRight(e) ? spot(e.to).col - spot(e.from).col : 0);
    mine.sort((a, b) => Number(!forwardRight(a)) - Number(!forwardRight(b)) || options(a).length - options(b).length
      || reach(a) - reach(b));
    for (const e of mine) {
      const t = taken.get(n.id)!;
      const side = options(e).find((s) => !t.has(s)) ?? options(e)[0];
      t.add(side);
      exitSide.set(e.id, side);
    }
  }
  // other steps: forward connectors leave on the right; loops leave towards the lane they go to
  for (const e of model.edges) {
    if (exitSide.has(e.id)) continue;
    if (forwardRight(e)) { exitSide.set(e.id, "right"); continue; }
    const t = taken.get(e.from)!;
    const dir = vertical(e.from, e.to);
    const options: Side[] = dir === "up" ? ["top", "right"] : dir === "down" ? ["bottom", "right"] : ["top", "bottom", "right"];
    const side = options.find((s) => s === "right" || !t.has(s))!;
    if (side !== "right") t.add(side);
    exitSide.set(e.id, side);
  }
  // loops: the channel they run in, and where they come in
  const loopChannel = new Map<string, "top" | "bottom">();
  for (const e of model.edges) {
    if (entrySide.has(e.id)) continue;
    const exit = exitSide.get(e.id)!;
    const dir = vertical(e.from, e.to);
    const ch = exit === "top" ? "top" : exit === "bottom" ? "bottom" : dir === "down" ? "bottom" : "top";
    loopChannel.set(e.id, ch);
    const t = taken.get(e.to)!;
    const into: Side = dir === "level" && !t.has(ch) && byId.get(e.to)!.kind !== "decision" ? ch : "right";
    if (into !== "right") t.add(into);
    entrySide.set(e.id, into);
  }

  // --- ports: several connectors on one side of a box are spread along it -------------------------
  const attach = new Map<string, { edge: string; other: number }[]>();   // "id:side" -> connectors
  for (const e of model.edges) {
    const a = `${e.from}:${exitSide.get(e.id)}`, b = `${e.to}:${entrySide.get(e.id)}`;
    attach.set(a, [...(attach.get(a) ?? []), { edge: e.id, other: centreY(e.to) }]);
    attach.set(b, [...(attach.get(b) ?? []), { edge: e.id, other: centreY(e.from) }]);
  }
  for (const list of attach.values()) list.sort((p, q) => p.other - q.other || p.edge.localeCompare(q.edge));

  // --- runs: every vertical run in a gap and horizontal run in a channel, then tracks ------------------
  const gapRuns = new Map<number, Run[]>();
  const chRuns = new Map<string, Run[]>();
  const gapRun = (gap: number, y1: number, y2: number) => {
    const r: Run = { lo: Math.min(y1, y2), hi: Math.max(y1, y2) };
    gapRuns.set(gap, [...(gapRuns.get(gap) ?? []), r]);
    return r;
  };
  const chRun = (li: number, side: "top" | "bottom", x1: number, x2: number) => {
    const r: Run = { lo: Math.min(x1, x2), hi: Math.max(x1, x2) };
    const k = `${li}:${side}`;
    chRuns.set(k, [...(chRuns.get(k) ?? []), r]);
    return r;
  };
  const portRel = (id: string, side: Side, edge: string) => {   // the port's offset in its lane's box area
    const n = byId.get(id)!;
    const list = attach.get(`${id}:${side}`) ?? [];
    if (side === "top") return rel.get(id)!;
    if (side === "bottom") return rel.get(id)! + n.h;
    if (n.kind === "decision") return rel.get(id)! + n.h / 2;
    const i = Math.max(0, list.findIndex((a) => a.edge === edge));
    return rel.get(id)! + (n.h * (i + 1)) / (list.length + 1);
  };
  // is a horizontal line at this offset of a lane clear of boxes across these columns?
  const clear = (li: number, at: number, c1: number, c2: number) => model.nodes.every((n) => {
    const s = spot(n.id);
    if (s.li !== li || s.col < c1 || s.col > c2) return true;
    return at < rel.get(n.id)! - 4 || at > rel.get(n.id)! + n.h + 4;
  });
  const cellFree = (li: number, col: number) => !(g.cells.get(cellKey(li, col))?.length) && !g.reserved.has(cellKey(li, col));

  const labelNeed = new Map<number, number>();   // gaps that hold a decision's outcome label
  const plans: Plan[] = [];
  for (const e of model.edges) {
    const u = byId.get(e.from)!, v = byId.get(e.to)!;
    const su = spot(u.id), sv = spot(v.id);
    const exit = exitSide.get(e.id)!, entry = entrySide.get(e.id)!;
    const ey = portRel(u.id, exit, e.id), ty = portRel(v.id, entry, e.id);
    if (u.kind === "decision" && exit === "right" && e.label_w) {
      const base = su.col + 1 >= C ? EDGE_GAP : GAP;
      const need = e.label_w + 11 - (roomRight(u.id) - base);
      labelNeed.set(su.col + 1, Math.max(labelNeed.get(su.col + 1) ?? 0, need));
    }
    if (isLink(e)) {
      plans.push({ edge: e, build: (geo) => [geo.port(u.id, exit, e.id), geo.port(v.id, entry, e.id)] });
      continue;
    }
    if (forwardRight(e) && exit === "right") {
      const sameLevel = su.li === sv.li && Math.abs(ey - ty) < 0.5;
      const viaLast = clear(su.li, ey, su.col + 1, sv.col - 1);
      const viaFirst = clear(sv.li, ty, su.col + 1, sv.col - 1);
      if (sameLevel && viaLast) {
        plans.push({ edge: e, build: (geo) => [geo.port(u.id, exit, e.id), geo.port(v.id, entry, e.id)] });
      } else if (viaLast || viaFirst) {
        const gap = viaLast ? sv.col : su.col + 1;
        const run = gapRun(gap, approxY(su.li, ey), approxY(sv.li, ty));
        plans.push({ edge: e, build: (geo) => {
          const [x1, y1] = geo.port(u.id, exit, e.id);
          const [x2, y2] = geo.port(v.id, entry, e.id);
          const gx = geo.gapX(gap, run);
          return [[x1, y1], [gx, y1], [gx, y2], [x2, y2]];
        } });
      } else {
        const side = sv.li > su.li ? "bottom" : "top";
        const r1 = gapRun(su.col + 1, approxY(su.li, ey), approxCh(su.li, side));
        const rc = chRun(su.li, side, approxGap(su.col + 1), approxGap(sv.col));
        const r2 = gapRun(sv.col, approxCh(su.li, side), approxY(sv.li, ty));
        plans.push({ edge: e, build: (geo) => {
          const [x1, y1] = geo.port(u.id, exit, e.id);
          const [x2, y2] = geo.port(v.id, entry, e.id);
          const g1 = geo.gapX(su.col + 1, r1), g2 = geo.gapX(sv.col, r2), cy = geo.chY(su.li, side, rc);
          return [[x1, y1], [g1, y1], [g1, cy], [g2, cy], [g2, y2], [x2, y2]];
        } });
      }
      continue;
    }
    if (forwardRight(e)) {
      // a decision's corner, straight up or down to the next step's level, then across
      const side = exit as "top" | "bottom";
      const between = [];
      for (let l = Math.min(su.li, sv.li) + 1; l < Math.max(su.li, sv.li); l++) between.push(l);
      const towards = (side === "top" && sv.li < su.li) || (side === "bottom" && sv.li > su.li);
      if (towards && between.every((l) => cellFree(l, su.col)) && cellFree(sv.li, su.col) && clear(sv.li, ty, su.col + 1, sv.col - 1)) {
        plans.push({ edge: e, build: (geo) => {
          const [x1, y1] = geo.port(u.id, exit, e.id);
          const [x2, y2] = geo.port(v.id, entry, e.id);
          return [[x1, y1], [x1, y2], [x2, y2]];
        } });
      } else {
        const rc = chRun(su.li, side, approxCentre(su.col), approxGap(sv.col));
        const r2 = gapRun(sv.col, approxCh(su.li, side), approxY(sv.li, ty));
        plans.push({ edge: e, build: (geo) => {
          const [x1, y1] = geo.port(u.id, exit, e.id);
          const [x2, y2] = geo.port(v.id, entry, e.id);
          const cy = geo.chY(su.li, side, rc), gx = geo.gapX(sv.col, r2);
          return [[x1, y1], [x1, cy], [gx, cy], [gx, y2], [x2, y2]];
        } });
      }
      continue;
    }
    // a loop back (or a step that cannot be reached going right): out to a channel, back along it
    const ch = loopChannel.get(e.id)!;
    const g1 = su.col + 1, g2 = sv.col + 1;
    if (exit === "right" && entry === "right" && g1 === g2) {
      const run = gapRun(g1, approxY(su.li, ey), approxY(sv.li, ty));
      plans.push({ edge: e, build: (geo) => {
        const [x1, y1] = geo.port(u.id, exit, e.id);
        const [x2, y2] = geo.port(v.id, entry, e.id);
        const gx = geo.gapX(g1, run);
        return [[x1, y1], [gx, y1], [gx, y2], [x2, y2]];
      } });
      continue;
    }
    const startX = exit === "right" ? approxGap(g1) : approxCentre(su.col);
    const endX = entry === "right" ? approxGap(g2) : approxCentre(sv.col);
    const r1 = exit === "right" ? gapRun(g1, approxY(su.li, ey), approxCh(su.li, ch)) : null;
    const rc = chRun(su.li, ch, startX, endX);
    const r2 = entry === "right" ? gapRun(g2, approxCh(su.li, ch), approxY(sv.li, ty)) : null;
    plans.push({ edge: e, build: (geo) => {
      const [x1, y1] = geo.port(u.id, exit, e.id);
      const [x2, y2] = geo.port(v.id, entry, e.id);
      const cy = geo.chY(su.li, ch, rc);
      const pts: Point[] = [[x1, y1]];
      if (r1) { const gx = geo.gapX(g1, r1); pts.push([gx, y1], [gx, cy]); } else pts.push([x1, cy]);
      if (r2) { const gx = geo.gapX(g2, r2); pts.push([gx, cy], [gx, y2]); } else pts.push([x2, cy]);
      pts.push([x2, y2]);
      return pts;
    } });
  }

  const assign = (runs: Run[]) => {
    const tracks: [number, number][][] = [];
    for (const r of [...runs].sort((a, b) => (b.hi - b.lo) - (a.hi - a.lo) || a.lo - b.lo)) {
      let t = tracks.findIndex((spans) => spans.every(([a, b]) => r.hi + 3 < a || r.lo - 3 > b));
      if (t < 0) { t = tracks.length; tracks.push([]); }
      tracks[t].push([r.lo, r.hi]);
      r.track = t;
    }
    return tracks.length;
  };
  const gapTracks = new Map([...gapRuns].map(([gap, runs]) => [gap, assign(runs)]));
  const chTracks = new Map([...chRuns].map(([k, runs]) => [k, assign(runs)]));

  // --- coordinates -----------------------------------------------------------------------------
  const gapW = Array.from({ length: C + 1 }, (_, gap) => {
    const n = gapTracks.get(gap) ?? 0;
    const base = gap === 0 || gap === C ? EDGE_GAP : GAP;
    return Math.max(n ? Math.max(GAP, n * TRACK + 12) : base, labelNeed.get(gap) ?? 0);
  });
  const chH = (li: number, side: "top" | "bottom") => Math.max(CHANNEL, (chTracks.get(`${li}:${side}`) ?? 0) * TRACK + 6);
  const left = MARGIN + titleW;
  const colX: number[] = [];
  let x = left + gapW[0];
  for (let c = 0; c < C; c++) { colX.push(x); x += colW[c] + gapW[c + 1]; }
  const width = x + MARGIN;
  const gapLeft = (gap: number) => (gap === 0 ? left : colX[gap - 1] + colW[gap - 1]);
  const bandW = (p: ProcModel["phases"][number]) => {
    const cols = model.nodes.filter((n) => n.phase === p.id).map((n) => spot(n.id).col);
    return cols.length ? colX[Math.max(...cols)] + colW[Math.max(...cols)] - colX[Math.min(...cols)] + GAP : Infinity;
  };
  const phaseH = model.phases.every((p) => (p.label_w ?? 0) + 10 <= bandW(p)) ? PHASE_H[0] : PHASE_H[1];
  const laneY: number[] = [];
  const laneH: number[] = [];
  let y = MARGIN + phaseH;
  for (let li = 0; li < L; li++) {
    laneY.push(y);
    laneH.push(Math.max(chH(li, "top") + areaH[li] + chH(li, "bottom"), model.lanes[li].min_h ?? 0));
    y += laneH[li];
  }
  const height = y + MARGIN;
  // the box area sits between the channels; a lane taller than that (for its title) centres it
  const areaTop = (li: number) => laneY[li] + chH(li, "top") + (laneH[li] - chH(li, "top") - areaH[li] - chH(li, "bottom")) / 2;
  const boxes = new Map<string, Box>(model.nodes.map((n) => {
    const s = spot(n.id);
    return [n.id, { x: colX[s.col] + (colW[s.col] - n.w) / 2, y: areaTop(s.li) + rel.get(n.id)!, w: n.w, h: n.h }];
  }));
  const geo: Geo = {
    gapX: (gap, run) => {
      const n = gapTracks.get(gap) ?? 1;
      return gapLeft(gap) + gapW[gap] / 2 + (run.track! - (n - 1) / 2) * TRACK;
    },
    chY: (li, side, run) => {
      const n = chTracks.get(`${li}:${side}`) ?? 1;
      const h = chH(li, side);
      const top = side === "top" ? areaTop(li) - h : areaTop(li) + areaH[li];
      return top + h / 2 + (run.track! - (n - 1) / 2) * TRACK;
    },
    port: (id, side, edge) => {
      const b = boxes.get(id)!;
      const s = spot(id);
      const py = areaTop(s.li) + portRel(id, side, edge);
      if (side === "left") return [b.x, py];
      if (side === "right") return [b.x + b.w, py];
      return [b.x + b.w / 2, py];
    },
  };

  const edges: Record<string, Route> = {};
  const taken_ = [...boxes.values()];   // steps, then each label as it is placed
  for (const plan of plans) {
    const points = dedupe(plan.build(geo)).map(([px, py]) => [round(px), round(py)] as Point);
    const route: Route = { points };
    if (plan.edge.label) {
      route.label = labelBox(points, plan.edge, byId.get(plan.edge.from)!.kind === "decision", MARGIN, width - MARGIN, taken_);
      taken_.push(route.label);
    }
    edges[plan.edge.id] = route;
  }
  const nodes: Record<string, Box> = {};
  for (const [id, b] of boxes) nodes[id] = { x: round(b.x), y: round(b.y), w: b.w, h: b.h };

  // phases: bands of whole columns, split in the middle of the gap between them
  const right = width - MARGIN;
  const used = model.phases.map((p) => {
    const cols = model.nodes.filter((n) => n.phase === p.id).map((n) => spot(n.id).col);
    return { p, first: Math.min(...cols), last: Math.max(...cols) };
  }).filter((b) => Number.isFinite(b.first));
  const phases = used.map((b, i) => {
    const x0 = i === 0 ? left : gapLeft(b.first) + gapW[b.first] / 2;
    const x1 = i === used.length - 1 ? right : gapLeft(b.last + 1) + gapW[b.last + 1] / 2;
    return { id: b.p.id, label: `${b.p.number} ${b.p.title}`, x: round(x0), y: MARGIN, w: round(x1 - x0), h: round(height - 2 * MARGIN) };
  });

  return {
    schema: "gxp.layout/v2",
    model_sha: model.model_sha,
    engine: { name: "elkjs", version: ELK_VERSION, method: METHOD },
    width: round(width),
    height: round(height),
    title_w: titleW,
    phase_h: phaseH,
    lanes: model.lanes.map((l, i) => ({ id: l.id, x: MARGIN, y: round(laneY[i]), w: round(width - 2 * MARGIN), h: round(laneH[i]) })),
    phases,
    nodes,
    edges,
    metrics: { columns: C, stack: 0, drops: true, print_mm_per_px: 0, ...count(Object.values(edges).map((e) => e.points)) },
  };
}

// Where a connector's label goes: an outcome beside the corner of its decision, other labels on their
// longest straight run. An outcome tries each side of its line in turn and takes the first place that
// covers no step and no label already placed (the API refuses a layout where one does).
function labelBox(points: Point[], edge: ProcEdge, fromDecision: boolean, minX: number, maxX: number, taken: Box[]): Box {
  const w = (edge.label_w ?? 6 * (edge.label?.length ?? 0)) + 6;
  const [[x1, y1], [x2, y2]] = points;
  if (fromDecision) {
    const box = (x: number, y: number): Box => ({ x: round(x), y: round(y), w, h: LABEL_H });
    const candidates = Math.abs(y1 - y2) < 0.5
      ? [y1 - 3 - LABEL_H, y1 + 3].map((y) => box(x2 > x1 ? x1 + 3 : x1 - 3 - w, y))   // above the line, then below
      : [x1 + 4, x1 - 4 - w].map((x) => box(x, y2 < y1 ? y1 - 3 - LABEL_H : y1 + 3));   // right of the line, then left
    const inside = candidates.filter((b) => b.x >= minX && b.x + b.w <= maxX);
    return inside.find((b) => !taken.some((t) => overlaps(b, t))) ?? inside[0] ?? candidates[0];
  }
  const segs = points.slice(1).map((p, i) => [points[i], p] as [Point, Point]);
  const flat = segs.filter(([a, b]) => Math.abs(a[1] - b[1]) < 0.5 && Math.abs(a[0] - b[0]) >= w + 10);
  if (flat.length) {
    const [a, b] = flat.reduce((m, s) => (Math.abs(s[0][0] - s[1][0]) > Math.abs(m[0][0] - m[1][0]) ? s : m));
    return { x: round((a[0] + b[0]) / 2 - w / 2), y: round(a[1] - LABEL_H / 2), w, h: LABEL_H };
  }
  const [a, b] = segs.reduce((m, s) => (Math.hypot(s[0][0] - s[1][0], s[0][1] - s[1][1]) > Math.hypot(m[0][0] - m[1][0], m[0][1] - m[1][1]) ? s : m));
  return { x: round(a[0] + 4), y: round((a[1] + b[1]) / 2 - LABEL_H / 2), w, h: LABEL_H };
}

function overlaps(a: Box, b: Box): boolean {
  return Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x) > 1 && Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y) > 1;
}

function dedupe(points: Point[]): Point[] {
  const out: Point[] = [];
  for (const p of points) {
    const last = out[out.length - 1];
    if (last && Math.abs(last[0] - p[0]) < 0.25 && Math.abs(last[1] - p[1]) < 0.25) continue;
    // drop a middle point that sits on a straight line
    if (out.length >= 2) {
      const a = out[out.length - 2];
      if ((Math.abs(a[0] - last[0]) < 0.25 && Math.abs(last[0] - p[0]) < 0.25) || (Math.abs(a[1] - last[1]) < 0.25 && Math.abs(last[1] - p[1]) < 0.25)) {
        out[out.length - 1] = p;
        continue;
      }
    }
    out.push(p);
  }
  return out;
}

function count(routes: Point[][]): { crossings: number; bends: number } {
  const segs = routes.map((r) => r.slice(1).map((p, i) => [r[i], p] as [Point, Point]));
  let crossings = 0;
  for (let i = 0; i < segs.length; i++) {
    for (let j = i + 1; j < segs.length; j++) {
      for (const [a, b] of segs[i]) {
        for (const [c, d] of segs[j]) {
          const h1 = Math.abs(a[1] - b[1]) < 0.25;
          const h2 = Math.abs(c[1] - d[1]) < 0.25;
          if (h1 === h2) continue;
          const [hs, he, vs, ve] = h1 ? [a, b, c, d] : [c, d, a, b];
          const x = vs[0];
          const y = hs[1];
          if (x > Math.min(hs[0], he[0]) + 0.5 && x < Math.max(hs[0], he[0]) - 0.5 && y > Math.min(vs[1], ve[1]) + 0.5 && y < Math.max(vs[1], ve[1]) - 0.5) crossings++;
        }
      }
    }
  }
  return { crossings, bends: routes.reduce((s, r) => s + Math.max(0, r.length - 2), 0) };
}
