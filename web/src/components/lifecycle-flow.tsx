"use client";

import { ChevronLeft, ChevronRight, Pause, Play, RotateCcw } from "lucide-react";
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";

import { LANES, edgesOf, type LaneId, type Lifecycle } from "@/lib/lifecycles";

const STEP_MS = 2000;
const LANE = Object.fromEntries(LANES.map((l) => [l.id, l])) as Record<LaneId, (typeof LANES)[number]>;

type Wire = { d: string; lx: number; ly: number; down: boolean };

// One lifecycle as swimlanes: each step sits in the lane of whoever does it, arrows show where it goes
// next, and a walkthrough moves a marker along the route one step at a time. On a narrow screen the lanes
// fold into one list with the actor named on each step.
export function LifecycleFlow({ flow }: { flow: Lifecycle }) {
  const steps = flow.steps;
  const N = steps.length;
  const edges = useMemo(() => edgesOf(steps), [steps]);

  const [at, setAt] = useState(-1);
  const [playing, setPlaying] = useState(false);
  const [ended, setEnded] = useState(false);
  const [spot, setSpot] = useState<LaneId | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const [wires, setWires] = useState<Wire[] | null>(null);
  const [barH, setBarH] = useState(0);

  const boxRef = useRef<HTMLDivElement>(null);
  const gridRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const tokenRef = useRef<SVGCircleElement>(null);
  const haloRef = useRef<SVGCircleElement>(null);
  const prevRef = useRef(-1);
  const playerRef = useRef<HTMLDivElement>(null);
  const followRef = useRef({ at: -1, playing: false });
  const startedRef = useRef(false);

  // Arrows are measured from the laid-out steps, so they follow the text as it wraps.
  const measure = useCallback(() => {
    const grid = gridRef.current, svg = svgRef.current;
    if (!grid || !svg || getComputedStyle(svg).display === "none") { setWires(null); return; }
    const card = (i: number) => {
      const el = grid.querySelector<HTMLElement>(`[data-step="${i}"]`)!;
      const l = el.offsetLeft, t = el.offsetTop, w = el.offsetWidth, h = el.offsetHeight;
      // A decision is a diamond with its caption beneath: branches leave from the diamond's side corner.
      const kite = el.querySelector<HTMLElement>("[data-kite]");
      if (kite) {
        const kl = l + kite.offsetLeft;
        return { l: kl, r: kl + kite.offsetWidth, t, b: t + h, cx: l + w / 2, cy: t + kite.offsetTop + kite.offsetHeight / 2 };
      }
      return { l, r: l + w, t, b: t + h, cx: l + w / 2, cy: t + h / 2 };
    };
    const right = grid.offsetWidth;
    let track = 0;
    setWires(edges.map((e) => {
      const a = card(e.from), b = card(e.to);
      if (!e.back && e.to === e.from + 1) {
        const mid = a.b + (b.t - a.b) / 2;
        const d = Math.abs(a.cx - b.cx) < 1 ? `M${a.cx},${a.b}V${b.t}` : `M${a.cx},${a.b}V${mid}H${b.cx}V${b.t}`;
        return { d, lx: a.cx + 6, ly: a.b + 13, down: true };
      }
      const x = right + 14 + (track++ % 5) * 11;
      const ya = a.cy + (e.back ? 8 : -8), yb = b.cy + (e.back ? -8 : 8);
      return { d: `M${a.r},${ya}H${x}V${yb}H${b.r}`, lx: a.r + 6, ly: ya - 6, down: false };
    }));
  }, [edges]);

  // The lane headings stick just below the controls, whose height changes with the caption.
  useLayoutEffect(() => {
    const bar = playerRef.current;
    if (!bar) return;
    const sizeBar = () => setBarH(bar.offsetHeight);
    sizeBar();
    const sizes = new ResizeObserver(sizeBar);
    sizes.observe(bar);
    return () => sizes.disconnect();
  }, []);

  useLayoutEffect(() => {
    const grid = gridRef.current;
    if (!grid) return;
    measure();
    const sizes = new ResizeObserver(measure);
    sizes.observe(grid);
    document.fonts?.ready.then(measure);
    return () => sizes.disconnect();
  }, [measure]);

  // The walkthrough: one step every two seconds until the route ends.
  useEffect(() => {
    if (!playing || at >= N - 1) return;
    const t = setTimeout(() => {
      setAt(at + 1);
      if (at + 1 >= N - 1) { setPlaying(false); setEnded(true); }
    }, at < 0 ? 300 : STEP_MS);
    return () => clearTimeout(t);
  }, [playing, at, N]);

  // The marker travels the arrow between the last step and this one, when there is one.
  useEffect(() => {
    const from = prevRef.current;
    prevRef.current = at;
    const dot = tokenRef.current, halo = haloRef.current;
    if (from < 0 || at < 0 || !dot || !wires || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const n = edges.findIndex((e) => e.from === from && e.to === at);
    const path = n < 0 ? null : svgRef.current?.querySelector<SVGPathElement>(`path[data-n="${n}"]`);
    if (!path) return;
    const L = path.getTotalLength(), t0 = performance.now(), dur = Math.min(900, 300 + L * 1.2);
    let frame = 0;
    const run = (now: number) => {
      const u = Math.min(1, (now - t0) / dur), e = u < 0.5 ? 2 * u * u : 1 - (-2 * u + 2) ** 2 / 2;
      const p = path.getPointAtLength(e * L);
      const fade = u < 0.9 ? 1 : (1 - u) * 10;
      dot.setAttribute("cx", String(p.x));
      dot.setAttribute("cy", String(p.y));
      dot.style.opacity = String(fade);
      halo?.setAttribute("cx", String(p.x));
      halo?.setAttribute("cy", String(p.y));
      if (halo) halo.style.opacity = String(fade * 0.28);
      if (u < 1) frame = requestAnimationFrame(run);
    };
    frame = requestAnimationFrame(run);
    return () => { cancelAnimationFrame(frame); dot.style.opacity = "0"; if (halo) halo.style.opacity = "0"; };
  }, [at, edges, wires]);

  // The page follows the walkthrough like a camera: while it plays, the current step is kept centred in the
  // space under the controls (measured as they will be once stuck to the top, not where they sit before the
  // page has scrolled). Stepping by hand only scrolls when the step is out of view.
  useEffect(() => {
    const card = at < 0 ? null : gridRef.current?.querySelector<HTMLElement>(`[data-step="${at}"]`);
    const bar = playerRef.current;
    // Only a new step or pressing play moves the page; pausing (often by scrolling) never pulls it back.
    const moved = at !== followRef.current.at, resumed = playing && !followRef.current.playing;
    followRef.current = { at, playing };
    if (!card || !bar || !(moved || resumed)) return;
    const r = card.getBoundingClientRect();
    const head = gridRef.current?.querySelector<HTMLElement>("[data-lane-head]");
    const headH = head && getComputedStyle(head).display !== "none" ? head.offsetHeight + 8 : 0;
    const top = bar.offsetHeight + headH + 16, bottom = window.innerHeight - 16;
    if (!playing && r.top >= Math.max(top, bar.getBoundingClientRect().bottom + 16) && r.bottom <= bottom) return;
    const room = bottom - top;
    window.scrollTo({
      top: window.scrollY + r.top - top - Math.max(0, (room - r.height) / 2),
      behavior: window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth",
    });
  }, [at, playing]);

  // Scrolling by hand during the walkthrough hands control back: it pauses rather than pulling the page away.
  useEffect(() => {
    if (!playing) return;
    const keys = new Set(["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " "]);
    const stop = () => setPlaying(false);
    const key = (e: KeyboardEvent) => { if (keys.has(e.key) && !(e.target instanceof HTMLButtonElement)) stop(); };
    window.addEventListener("wheel", stop, { passive: true });
    window.addEventListener("touchmove", stop, { passive: true });
    window.addEventListener("keydown", key);
    return () => {
      window.removeEventListener("wheel", stop);
      window.removeEventListener("touchmove", stop);
      window.removeEventListener("keydown", key);
    };
  }, [playing]);

  // Plays once by itself when the lanes come into view, unless the person prefers less motion.
  useEffect(() => {
    const box = boxRef.current;
    if (!box || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    const view = new IntersectionObserver(([e]) => {
      if (e.isIntersecting && !startedRef.current) { startedRef.current = true; setPlaying(true); }
      if (!e.isIntersecting) setPlaying(false);
    }, { rootMargin: "0px 0px -25% 0px" });
    view.observe(box);
    return () => view.disconnect();
  }, []);

  // A finished route stays lit for a moment, then the lanes fall back to their calm, muted state.
  useEffect(() => {
    if (!ended) return;
    const t = setTimeout(() => { setEnded(false); prevRef.current = -1; setAt(-1); }, 3500);
    return () => clearTimeout(t);
  }, [ended]);

  const play = () => {
    setEnded(false);
    startedRef.current = true;
    if (at >= N - 1) { prevRef.current = -1; setAt(-1); }
    setPlaying(true);
  };
  const stepTo = (i: number) => { setPlaying(false); setEnded(false); setAt(Math.max(0, Math.min(N - 1, i))); };

  const counts = LANES.map((l) => ({ lane: l, n: steps.filter((s) => s.lane === l.id).length })).filter((c) => c.n);
  const current = at >= 0 ? steps[at] : null;
  const live = (n: number) => edges[n].from === at;
  const hot = (n: number) => hover !== null && (edges[n].from === hover || edges[n].to === hover);
  const near = new Set(hover === null ? [] : edges.filter((e) => e.from === hover || e.to === hover).map((e) => (e.from === hover ? e.to : e.from)));
  const done = !playing && at === N - 1;
  // During a walkthrough the route so far is lit: the steps passed and the arrows actually taken between
  // consecutive steps. Everything still to come is muted.
  const walking = at >= 0;
  // Muting only happens while the walkthrough plays; stopped or paused, every step shows at full strength.
  const muting = playing && walking;
  const travelled = new Set<number>();
  for (let i = 1; i <= at; i++) { const n = edges.findIndex((e) => e.from === i - 1 && e.to === i); if (n >= 0) travelled.add(n); }
  const quiet = (id: LaneId) => (!!spot && spot !== id) || (muting && current?.lane !== id);
  const glow = (color: string, strength: number) => `color-mix(in srgb, ${color} ${strength}%, transparent)`;

  return (
    <div className="flow-stage @container flex flex-col gap-4 rounded-card p-3 sm:p-5">
      <div className="flex flex-wrap items-center gap-2" role="group" aria-label="Highlight one actor's steps">
        {counts.map(({ lane, n }) => (
          <button key={lane.id} type="button" aria-pressed={spot === lane.id} onClick={() => setSpot(spot === lane.id ? null : lane.id)}
            style={{ background: lane.tint, borderColor: spot === lane.id ? lane.color : "transparent" }}
            className={`inline-flex h-8 items-center gap-2 rounded-full border px-3 text-sm font-medium text-strong transition-opacity hover:border-line-strong ${spot && spot !== lane.id ? "opacity-50" : ""}`}>
            <span aria-hidden="true" className="size-2.5 rounded-full" style={{ background: lane.color }} />
            {lane.name}: {n} step{n === 1 ? "" : "s"}
          </button>
        ))}
        <span className="text-xs text-nav-muted">{spot ? "Select it again to show every actor." : "Select an actor to highlight their steps."}</span>
      </div>

      <div ref={playerRef} className="sticky top-0 z-10 grid grid-cols-1 items-center gap-x-4 gap-y-2.5 rounded-card border border-line bg-card px-3 py-2.5 shadow-card sm:grid-cols-[auto_minmax(0,1fr)]">
        <div className="flex gap-1.5">
          <button type="button" onClick={() => stepTo(at - 1)} disabled={at <= 0} aria-label="Previous step"
            className="grid size-10 place-items-center rounded-full border border-line text-strong hover:border-line-strong disabled:opacity-40"><ChevronLeft aria-hidden="true" className="size-4" /></button>
          <button type="button" onClick={() => (playing ? setPlaying(false) : play())}
            className="inline-flex h-10 items-center gap-2 rounded-full bg-ink px-4 text-sm font-semibold text-white hover:bg-ink-2">
            {playing ? <Pause aria-hidden="true" className="size-4" /> : done ? <RotateCcw aria-hidden="true" className="size-4" /> : <Play aria-hidden="true" className="size-4" />}
            {playing ? "Pause" : done ? "Replay" : at < 0 ? "Play" : "Resume"}
          </button>
          <button type="button" onClick={() => stepTo(at + 1)} disabled={at >= N - 1} aria-label="Next step"
            className="grid size-10 place-items-center rounded-full border border-line text-strong hover:border-line-strong disabled:opacity-40"><ChevronRight aria-hidden="true" className="size-4" /></button>
        </div>
        <p aria-live="polite" className="text-sm">
          {current ? (
            <>
              <span className="mr-2 font-medium tabular-nums text-faint">{at + 1} / {N}</span>
              <span className="font-semibold text-strong">{current.title}</span>
              <span className="font-medium text-muted"> · {LANE[current.lane].name}</span>
              {(current.next || current.end) && (
                <span className="block text-xs text-muted">
                  {current.next ? current.next.map(([to, label]) => `${label} → step ${to}`).join(" · ") : "End of this route"}
                </span>
              )}
            </>
          ) : (
            <><span className="mr-2 font-medium tabular-nums text-faint">{N} steps</span><span className="text-muted">Play to follow the route, or go through it one step at a time.</span></>
          )}
        </p>
        <div className="h-1 overflow-hidden rounded-full bg-line-soft sm:col-span-2">
          <div className="h-full rounded-full transition-[width,background-color] duration-500"
            style={{ width: `${at < 0 ? 0 : ((at + 1) / N) * 100}%`, background: current ? LANE[current.lane].color : "transparent" }} />
        </div>
      </div>

      <div ref={boxRef} className="relative @4xl:pr-[76px]" onPointerLeave={() => setHover(null)}>
        <div ref={gridRef} className="relative grid grid-cols-1 gap-2.5 @4xl:grid-cols-5 @4xl:gap-x-3 @4xl:gap-y-4">
          {LANES.map((l, k) => (
            <div key={l.id} className="contents">
              <div aria-hidden="true" className="hidden rounded-xl transition-[background-color] duration-500 @4xl:block"
                style={{ gridColumn: k + 1, gridRow: `1 / span ${N + 1}`, background: `color-mix(in srgb, ${l.color} ${quiet(l.id) ? 9 : muting ? 26 : 16}%, var(--color-nav))` }} />
              <div data-lane-head className={`sticky z-[5] hidden self-start rounded-xl border-t-[6px] px-3 pb-2 pt-2.5 text-sm font-semibold transition-[color,background-color,border-color] duration-500 @4xl:block ${quiet(l.id) ? "text-nav-muted" : "text-strong"}`}
                style={{
                  gridColumn: k + 1, gridRow: 1, top: barH + 8,
                  // a band of page colour around each heading covers the gaps, so arrows never show between them
                  boxShadow: "0 0 0 6px var(--color-nav), 0 -10px 0 6px var(--color-nav)",
                  borderColor: quiet(l.id) ? `color-mix(in srgb, ${l.color} 45%, var(--color-nav))` : l.color,
                  background: quiet(l.id) ? `color-mix(in srgb, ${l.tint} 22%, var(--color-nav))` : l.tint,
                }}>
                {l.name}<span className={`block text-xs font-normal ${quiet(l.id) ? "text-nav-muted" : "text-muted"}`}>{l.note}</span>
              </div>
              {flow.empty?.[l.id] && (
                <p className={`hidden self-center justify-self-center p-3 text-center text-sm font-medium [writing-mode:vertical-rl] rotate-180 @4xl:block ${spot === l.id ? "text-nav-text" : "text-nav-muted"}`}
                  style={{ gridColumn: k + 1, gridRow: `2 / span ${N}` }}>{flow.empty[l.id]}</p>
              )}
            </div>
          ))}

          {steps.map((s, i) => {
            const lane = LANE[s.lane];
            const on = i === at, seen = walking && i < at;
            // While playing, the steps still to come are muted ghosts. Otherwise only picking an actor mutes
            // the other actors' steps.
            const ahead = muting ? i > at : !!spot && s.lane !== spot;
            const place = {
              "--col": LANES.indexOf(lane) + 1, "--row": i + 2,
            } as React.CSSProperties;
            const badge = (
              <span className={`inline-flex h-6 min-w-6 items-center justify-center rounded-full px-1.5 text-xs font-semibold tabular-nums transition-transform ${on ? "scale-110" : ""}`}
                style={ahead ? { background: "rgb(255 255 255 / 0.14)", color: "var(--color-nav-muted)" } : { background: lane.color, color: lane.onColor }}>{i + 1}</span>
            );
            const who = <span className="mb-1.5 inline-block rounded-md px-2 text-xs font-medium text-strong @4xl:hidden" style={{ background: lane.tint }}>{lane.name}</span>;
            const grid = "@4xl:mx-1.5 @4xl:[grid-column:var(--col)] @4xl:[grid-row:var(--row)]";
            const fade = muting && spot && spot !== s.lane ? "opacity-25" : "";

            if (s.decision) {
              // A decision is drawn as a diamond holding the question; what it checks and where each answer
              // goes sit beneath it on the navy.
              return (
                <div key={i} data-step={i} onPointerEnter={() => setHover(playing ? null : i)} style={place}
                  className={`relative z-[2] flex flex-col items-center text-center text-sm transition-opacity duration-300 ${grid} ${on ? "z-[4]" : ""} ${ahead ? "ghost" : ""} ${fade}`}>
                  {who}
                  <Kite lift={on} shape={
                    <svg aria-hidden="true" viewBox="0 0 100 100" preserveAspectRatio="none" className="absolute inset-0 size-full overflow-visible"
                      style={{ filter: on ? `drop-shadow(0 0 6px ${glow(lane.color, 75)}) drop-shadow(0 0 18px ${glow(lane.color, 40)})` : seen ? `drop-shadow(0 0 6px ${glow(lane.color, 35)})` : undefined }}>
                      <polygon points="50,1 99,50 50,99 1,50" strokeLinejoin="round" vectorEffect="non-scaling-stroke"
                        fill={ahead ? "rgb(255 255 255 / 0.06)" : seen ? `color-mix(in srgb, ${lane.tint} 70%, var(--color-card))` : "var(--color-card)"}
                        stroke={ahead ? "rgb(255 255 255 / 0.2)" : lane.color} strokeWidth={on || near.has(i) ? 3 : 2}
                        strokeDasharray={s.planned ? "6 4" : undefined} />
                    </svg>
                  }>
                    {badge}
                    <p className="text-[13px] font-semibold leading-tight text-strong">{s.title}</p>
                  </Kite>
                  {s.detail && <p className="mt-2 leading-snug text-nav-muted">{s.detail}</p>}
                  {s.next && (
                    <div className="mt-2 flex flex-wrap justify-center gap-1.5">
                      {s.next.map(([to, label]) => <span key={label} className="rounded-md bg-white/10 px-2 text-xs font-medium text-nav-text">{label} → {to}</span>)}
                    </div>
                  )}
                </div>
              );
            }

            return (
              <div key={i} data-step={i} onPointerEnter={() => setHover(playing ? null : i)}
                style={{
                  ...place,
                  borderColor: ahead ? "rgb(255 255 255 / 0.16)" : lane.color,
                  background: ahead ? "rgb(255 255 255 / 0.06)" : seen ? `color-mix(in srgb, ${lane.tint} 70%, var(--color-card))` : "var(--color-card)",
                  boxShadow: on ? `0 0 0 2px ${lane.color}, 0 0 14px 2px ${glow(lane.color, 55)}, 0 0 34px 8px ${glow(lane.color, 22)}`
                    : seen ? `0 0 10px ${glow(lane.color, 22)}`
                    : near.has(i) ? `0 0 0 3px ${glow(lane.color, 22)}` : undefined,
                }}
                className={`relative z-[2] rounded-lg border-[1.5px] px-3 py-2.5 text-sm transition-[transform,box-shadow,opacity,background-color] duration-300 ${grid}
                  ${s.planned ? "border-dashed" : ""} ${on ? "z-[4] -translate-y-0.5" : ""} ${ahead ? "ghost" : ""} ${fade}`}>
                {who}
                <p className="font-semibold leading-snug text-strong">
                  <span className="mr-2 inline-block align-middle">{badge}</span>
                  {s.title}
                </p>
                {s.detail && <p className="mt-1.5 leading-snug text-muted">{s.detail}</p>}
                {(s.out || s.planned || s.tag || s.next) && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {s.out && <span className="rounded-md bg-sunken px-2 text-xs font-medium text-strong">{s.out}</span>}
                    {s.planned && <span className="rounded-md px-2 text-xs font-medium text-strong" style={{ background: lane.tint }}>Planned</span>}
                    {s.tag && <span className="rounded-md px-2 text-xs font-medium text-strong" style={{ background: lane.tint }}>{s.tag}</span>}
                    {s.next?.map(([to, label]) => <span key={label} className="rounded-md border border-line px-2 text-xs font-medium text-strong">{label} → {to}</span>)}
                  </div>
                )}
              </div>
            );
          })}
        </div>

        <svg ref={svgRef} aria-hidden="true" className="pointer-events-none absolute inset-0 z-[3] hidden size-full overflow-visible @4xl:block">
          <defs>
            {[{ id: "", color: "var(--wire)" }, ...LANES.map((l) => ({ id: `-${l.id}`, color: l.color }))].map((m) => (
              <marker key={m.id} id={`arrow-${flow.id}${m.id}`} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
                <path d="M0,0L10,5L0,10z" fill={m.color} />
              </marker>
            ))}
          </defs>
          {wires?.map((w, n) => {
            const lit = travelled.has(n), going = live(n);
            const laneId = lit ? steps[edges[n].to].lane : going && current ? current.lane : null;
            const color = laneId ? LANE[laneId].color : null;
            const dim = (hover !== null && !hot(n)) || !!spot || (muting && !lit && !going);
            return (
              <g key={n} className="transition-opacity duration-500" style={{ opacity: dim ? 0.18 : 1 }}>
                {color && <path d={w.d} fill="none" stroke={color} strokeOpacity={lit ? 0.14 : 0.1} strokeWidth={11} strokeLinecap="round" strokeLinejoin="round" />}
                {color && <path d={w.d} fill="none" stroke={color} strokeOpacity={lit ? 0.32 : 0.22} strokeWidth={5} strokeLinecap="round" strokeLinejoin="round" />}
                <path data-n={n} d={w.d} fill="none" markerEnd={`url(#arrow-${flow.id}${laneId ? `-${laneId}` : ""})`}
                  className={going ? "wire-live" : ""}
                  stroke={color ?? (hot(n) ? "var(--color-nav-text)" : "var(--wire)")}
                  strokeWidth={color ? 2.4 : hot(n) ? 2.4 : 1.6}
                  strokeDasharray={!color && edges[n].dashed ? "6 4" : undefined} />
                {edges[n].label && (
                  <text className="fill-nav-text text-xs font-semibold [paint-order:stroke]" stroke="var(--color-nav)" strokeWidth={4}>
                    {labelLines(edges[n].label).map((line, k, all) => (
                      <tspan key={k} x={w.lx} y={w.down ? w.ly + k * 14 : w.ly - (all.length - 1 - k) * 14}>{line}</tspan>
                    ))}
                  </text>
                )}
              </g>
            );
          })}
          <circle ref={haloRef} r={16} opacity={0} fill={current ? LANE[current.lane].color : "var(--color-ink)"} />
          <circle ref={tokenRef} r={7} opacity={0} stroke="var(--color-card)" strokeWidth={3}
            fill={current ? LANE[current.lane].color : "var(--color-ink)"} />
        </svg>
      </div>
    </div>
  );
}

// An arrow label longer than the narrow strip beside the lanes wraps onto two lines at the space nearest
// its middle, so "Changes requested" stays inside the navy stage.
function labelLines(label: string): string[] {
  if (label.length <= 12 || !label.includes(" ")) return [label];
  const mid = label.length / 2;
  const spaces = [...label.matchAll(/ /g)].map((m) => m.index);
  const cut = spaces.reduce((best, i) => (Math.abs(i - mid) < Math.abs(best - mid) ? i : best));
  return [label.slice(0, cut), label.slice(cut + 1)];
}

// A diamond that grows to fit its text. Text of width w and height h fits inside a diamond of width W only if
// the diamond is at least h / (1 - w / W) tall, so the height is worked out from the text as laid out.
function Kite({ lift, shape, children }: { lift: boolean; shape: React.ReactNode; children: React.ReactNode }) {
  const boxRef = useRef<HTMLDivElement>(null);
  const textRef = useRef<HTMLDivElement>(null);
  const [height, setHeight] = useState(112);

  useLayoutEffect(() => {
    const box = boxRef.current, text = textRef.current;
    if (!box || !text) return;
    const fit = () => {
      const W = box.offsetWidth;
      if (!W) return;
      const room = Math.max(0.25, 1 - (text.offsetWidth + 16) / W);
      setHeight(Math.max(112, Math.ceil((text.offsetHeight + 12) / room)));
    };
    fit();
    const sizes = new ResizeObserver(fit);
    sizes.observe(box);
    sizes.observe(text);
    return () => sizes.disconnect();
  }, []);

  return (
    <div ref={boxRef} data-kite style={{ height }}
      className={`relative grid w-full max-w-[17rem] place-items-center transition-transform duration-300 ${lift ? "-translate-y-0.5" : ""}`}>
      {shape}
      <div ref={textRef} className="relative flex max-w-[52%] flex-col items-center gap-1">{children}</div>
    </div>
  );
}
