"use client";

import "@xyflow/react/dist/style.css";

import {
  BaseEdge, Controls, EdgeLabelRenderer, Handle, MarkerType, Position, ReactFlow,
  type Edge, type EdgeProps, type Node, type NodeProps,
} from "@xyflow/react";
import { Maximize2, X } from "lucide-react";
import { memo, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";

import type { SopProcedure } from "@/lib/sop";
import type { Box, Layout, Point } from "@/lib/sop-layout";

// The interactive flowchart: React Flow draws the stored ELK layout (the same one the API draws the
// printed flowchart from), so the screen and the Word file show the same diagram. Roles are rows,
// the procedure reads left to right. Steps can be selected (mouse or keyboard) to show their full
// instruction and to highlight them in the text; nothing here can move a step out of its lane or
// change the procedure. Colours repeat what the shapes already say (task, decision, sub-process,
// start or end), so nothing depends on colour alone.

const INK = "#1c252e";
const MUTED = "#55616d";
const EDGE = "#3a4654";
const REWORK = "#8a4b20";
const BORDER = "#8a99a8";
const LANE_FILLS = ["#ffffff", "#f6f8fa"];
// the font the API measures every box with (Arial has the same metrics), so the wording fits its box
// on screen as it does in print, whatever the app's own font; the API also breaks the lines, so the
// browser never wraps them again (small zooms render text slightly wider than it scales)
const FONT = "'Liberation Sans', Arial, Helvetica, sans-serif";
const FILLS: Record<string, [string, string]> = {
  task: ["#e9f1fb", "#3b6a96"],
  subprocess: ["#efeaf8", "#5e4b8b"],
  decision: ["#fdf1d6", "#94660c"],
  start: ["#e2f2e7", "#2e6b45"],
  end: ["#e2f2e7", "#2e6b45"],
};

type StepData = { step: string | null; lines: string[]; kind: string; active: boolean; text: string };
type LaneData = { lines: string[]; fill: string; titleW: number };
type PhaseData = { label: string; head: number; first: boolean };
type RouteData = { points: Point[]; kind: string; label: string | null; box: Box | null };

const hidden = { opacity: 0, width: 1, height: 1, minWidth: 0, minHeight: 0, border: 0 };

function Label({ step, lines }: { step: string | null; lines: string[] }) {
  return (
    <div className="flex flex-col items-center justify-center text-center leading-[13.5px]" style={{ color: INK, fontSize: 11 }}>
      {step && <span className="whitespace-nowrap" style={{ color: MUTED, fontSize: 9.5, fontWeight: 700, lineHeight: "12px" }}>{step}</span>}
      {lines.map((l, i) => <span key={i} className="whitespace-nowrap">{l}</span>)}
    </div>
  );
}

const StepNode = memo(function StepNode({ data, width, height }: NodeProps<Node<StepData>>) {
  const w = width ?? 0;
  const h = height ?? 0;
  const [fill, stroke] = FILLS[data.kind] ?? FILLS.task;
  const ring = data.active ? "0 0 0 3px #794e78" : undefined;
  let shape: React.ReactNode;
  if (data.kind === "decision") {
    shape = (
      <svg width={w} height={h} className="absolute inset-0" aria-hidden>
        <polygon points={`${w / 2},1 ${w - 1},${h / 2} ${w / 2},${h - 1} 1,${h / 2}`} fill={fill} stroke={data.active ? "#794e78" : stroke}
          strokeWidth={data.active ? 3 : 1.2} />
      </svg>
    );
  } else if (data.kind === "start" || data.kind === "end") {
    shape = <div className="absolute inset-0" style={{ borderRadius: h / 2, background: fill, border: `${data.kind === "end" ? 2.2 : 1.2}px solid ${stroke}`, boxShadow: ring }} />;
  } else {
    shape = (
      <div className="absolute inset-0" style={{ borderRadius: 4, background: fill, border: `1.2px solid ${stroke}`, boxShadow: ring }}>
        {data.kind === "subprocess" && (
          <>
            <span className="absolute inset-y-0 left-[6px] w-px" style={{ background: stroke }} />
            <span className="absolute inset-y-0 right-[6px] w-px" style={{ background: stroke }} />
          </>
        )}
      </div>
    );
  }
  return (
    <div className="relative flex h-full w-full items-center justify-center" title={data.text} style={{ cursor: "pointer" }}>
      <Handle type="target" position={Position.Left} style={hidden} isConnectable={false} />
      {shape}
      <div className="relative px-1.5"><Label step={data.step} lines={data.lines} /></div>
      <Handle type="source" position={Position.Right} style={hidden} isConnectable={false} />
    </div>
  );
});

const LaneNode = memo(function LaneNode({ data, width, height }: NodeProps<Node<LaneData>>) {
  return (
    <div className="flex" style={{ width, height, background: data.fill, border: `0.8px solid ${BORDER}` }}>
      <div className="flex shrink-0 flex-col items-center justify-center px-1 text-center"
        style={{ width: data.titleW, background: "#e3e9ef", borderRight: `0.8px solid ${BORDER}`, color: INK, fontSize: 10, fontWeight: 700, lineHeight: "12px" }}>
        {data.lines.map((l, i) => <span key={i} className="whitespace-nowrap">{l}</span>)}
      </div>
    </div>
  );
});

const PhaseNode = memo(function PhaseNode({ data, width, height }: NodeProps<Node<PhaseData>>) {
  return (
    <div style={{ width, height }}>
      <div className="flex items-center justify-center px-1 text-center"
        style={{ height: data.head, background: "#eef2f6", border: `0.8px solid ${BORDER}`, color: "#3f4c59", fontSize: 9.5, fontWeight: 700, lineHeight: "11.5px" }}>
        {data.label}
      </div>
      {!data.first && <div style={{ height: (height ?? 0) - data.head, borderLeft: "0.9px dashed #b9c3cd" }} />}
    </div>
  );
});

const CornerNode = memo(function CornerNode({ width, height }: NodeProps<Node>) {
  return <div style={{ width, height, background: "#eef2f6", border: `0.8px solid ${BORDER}` }} />;
});

function roundedPath(points: Point[], r = 5): string {
  if (points.length < 2) return "";
  let d = `M ${points[0][0]} ${points[0][1]}`;
  for (let i = 1; i < points.length - 1; i++) {
    const [px, py] = points[i - 1];
    const [cx, cy] = points[i];
    const [nx, ny] = points[i + 1];
    const d1 = Math.hypot(cx - px, cy - py);
    const d2 = Math.hypot(nx - cx, ny - cy);
    const rr = Math.min(r, d1 / 2, d2 / 2);
    const ax = cx + ((px - cx) * rr) / d1;
    const ay = cy + ((py - cy) * rr) / d1;
    const bx = cx + ((nx - cx) * rr) / d2;
    const by = cy + ((ny - cy) * rr) / d2;
    d += ` L ${ax} ${ay} Q ${cx} ${cy} ${bx} ${by}`;
  }
  const last = points[points.length - 1];
  return `${d} L ${last[0]} ${last[1]}`;
}

const RouteEdge = memo(function RouteEdge({ id, data, markerEnd }: EdgeProps<Edge<RouteData>>) {
  if (!data) return null;
  const rework = data.kind === "rework";
  const colour = rework ? REWORK : EDGE;
  const box = data.box;
  return (
    <>
      <BaseEdge id={id} path={roundedPath(data.points)} markerEnd={markerEnd}
        style={{ stroke: colour, strokeWidth: 1.2, strokeDasharray: rework ? "6 3.5" : undefined }} />
      {/* labels sit in a layer above every connector, as in the printed flowchart, so no line crosses one */}
      {data.label && box && (
        <EdgeLabelRenderer>
          <div aria-hidden className="pointer-events-none absolute flex items-center justify-center whitespace-nowrap"
            style={{ transform: `translate(${box.x}px, ${box.y}px)`, width: box.w, height: box.h, background: "rgba(255,255,255,0.94)",
              fontSize: 9.5, lineHeight: 1, color: rework ? REWORK : INK }}>
            {data.label}
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
});

const nodeTypes = { step: StepNode, lane: LaneNode, phase: PhaseNode, corner: CornerNode };
const edgeTypes = { route: RouteEdge };

export function SopDiagram({ procedure, layout, active, onSelect, height = 560 }: {
  procedure: SopProcedure;
  layout: Layout;
  active?: string | null;
  onSelect?: (node: string) => void;
  height?: number;
}) {
  const nodes = useMemo<Node[]>(() => {
    const fixed = { selectable: false, draggable: false, focusable: false } as const;
    const first = layout.lanes[0];
    const corner: Node = {
      id: "corner", type: "corner", position: { x: first.x, y: first.y - layout.phase_h },
      width: layout.title_w, height: layout.phase_h, data: {}, zIndex: -1, ...fixed,
    };
    const lanes: Node<LaneData>[] = layout.lanes.map((l, i) => ({
      id: `lane:${l.id}`, type: "lane", position: { x: l.x, y: l.y }, width: l.w, height: l.h,
      data: { lines: procedure.lanes.find((x) => x.id === l.id)?.lines ?? [l.id], fill: LANE_FILLS[i % 2], titleW: layout.title_w },
      zIndex: -2, ...fixed,
    }));
    const phases: Node<PhaseData>[] = layout.phases.map((p, i) => ({
      id: `phase:${p.id}`, type: "phase", position: { x: p.x, y: p.y }, width: p.w, height: p.h,
      data: { label: p.label, head: layout.phase_h, first: i === 0 }, zIndex: -1, ...fixed,
    }));
    const lanesById = new Map(procedure.lanes.map((l) => [l.id, l.label]));
    const steps: Node<StepData>[] = procedure.nodes.map((n) => {
      const b = layout.nodes[n.id];
      return {
        id: n.id, type: "step", position: { x: b.x, y: b.y }, width: b.w, height: b.h, draggable: false,
        data: { step: n.step, lines: n.lines, kind: n.kind, active: active === n.id, text: n.text },
        ariaLabel: `${n.step ? `Step ${n.step}, ` : ""}${lanesById.get(n.lane)}: ${n.text}`,
      };
    });
    return [corner, ...lanes, ...phases, ...steps];
  }, [procedure, layout, active]);

  const edges = useMemo<Edge<RouteData>[]>(() => procedure.edges.flatMap((e) => {
    const route = layout.edges[e.id];
    if (!route) return [];
    const rework = e.kind === "rework";
    return [{
      id: e.id, source: e.from, target: e.to, type: "route", selectable: false, focusable: false,
      markerEnd: { type: MarkerType.ArrowClosed, width: 13, height: 13, color: rework ? REWORK : EDGE },
      data: { points: route.points, kind: e.kind, label: e.label, box: route.label ?? null },
    }];
  }), [procedure, layout]);

  const [full, setFull] = useState(false);
  const close = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    if (!full) return;
    close.current?.focus();
    const onKey = (e: KeyboardEvent) => { if (e.key === "Escape") setFull(false); };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [full]);

  const flow = (
    // keyed by the model: a changed procedure (an answer, a role or step change) is fitted to the box again
    <ReactFlow key={layout.model_sha} nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes}
      fitView fitViewOptions={{ padding: 0.03 }} minZoom={0.2} maxZoom={2.5}
      nodesDraggable={false} nodesConnectable={false} elementsSelectable
      zoomOnScroll={false} panOnScroll
      onNodeClick={(_, node) => node.type === "step" && onSelect?.(node.id)}
      aria-label={`Swimlane flowchart: ${procedure.title}`}>
      <Controls showInteractive={false} position="top-right" />
    </ReactFlow>
  );

  return (
    <>
      <div className="flex flex-col gap-1.5">
        <div className="flex justify-end">
          <button type="button" onClick={() => setFull(true)}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-line bg-white px-2.5 text-xs font-semibold text-strong hover:bg-page">
            <Maximize2 aria-hidden="true" className="size-3.5" /> Full screen
          </button>
        </div>
        <div style={{ height, fontFamily: FONT }} className="overflow-hidden rounded-xl border border-line bg-white">
          {!full && flow}
        </div>
      </div>
      {/* the same flowchart over the whole window: a wide procedure is readable without zooming (in
          a portal: the draft panel is sticky, and an overlay inside it would stay under its neighbours) */}
      {full && createPortal(
        <div role="dialog" aria-modal="true" aria-label={`Flowchart: ${procedure.title}`}
          className="fixed inset-0 z-[1000] flex flex-col bg-black/50 p-3 sm:p-6" onClick={() => setFull(false)}>
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl bg-white" onClick={(e) => e.stopPropagation()}>
            <div className="flex items-center justify-between gap-3 border-b border-line px-4 py-2">
              <p className="text-sm font-semibold text-strong">{procedure.title} · flowchart</p>
              <button ref={close} type="button" onClick={() => setFull(false)}
                className="inline-flex min-h-9 items-center gap-1.5 rounded-lg px-2.5 text-sm font-semibold text-strong hover:bg-page">
                <X aria-hidden="true" className="size-4" /> Close
              </button>
            </div>
            <div className="min-h-0 flex-1" style={{ fontFamily: FONT }}>{flow}</div>
          </div>
        </div>,
        document.body,
      )}
    </>
  );
}
