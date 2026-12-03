import { Briefcase, ChevronRight, CircleAlert, CircleCheck, ClipboardCheck, Clock, FileText, GraduationCap, type LucideIcon } from "lucide-react";
import Link from "next/link";

import { REGION_NAME, STATE_SHORT, STATE_TEXT, type RegionState } from "@/lib/library";

// Shared parts of the knowledge pack library screens: buttons, breadcrumbs, page header, icon tiles
// and the per-region status chips, on an 8px spacing scale.

export const btn = {
  primary: "inline-flex h-11 items-center justify-center gap-2 rounded-full action-primary px-5 text-base font-semibold disabled:cursor-not-allowed",
  secondary: "inline-flex h-11 items-center justify-center gap-2 rounded-lg border border-line-control bg-card px-4 text-base font-semibold text-strong hover:bg-page disabled:opacity-50",
  small: "inline-flex h-9 items-center justify-center gap-1.5 rounded-lg border border-line-control bg-card px-3 text-sm font-semibold text-strong hover:bg-page disabled:opacity-50",
  smallPrimary: "inline-flex h-9 items-center justify-center gap-1.5 rounded-full action-primary px-3 text-sm font-semibold disabled:cursor-not-allowed",
  ghost: "inline-flex h-8 items-center justify-center gap-1.5 rounded-lg px-2.5 text-sm font-semibold text-muted hover:bg-sunken hover:text-strong disabled:opacity-50",
};

export const field = "w-full rounded-lg border border-line-strong bg-card px-3 py-2 text-sm text-strong placeholder:text-faint focus:border-brand";

export const panel = "rounded-card border border-line bg-card shadow-card";

export const when = (iso: string | null, withTime = false) => iso
  ? new Date(iso).toLocaleString("en-GB", withTime
    ? { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" }
    : { day: "numeric", month: "short", year: "numeric" })
  : "Never";

export function Breadcrumbs({ items }: { items: { label: string; href?: string }[] }) {
  return (
    <nav aria-label="Breadcrumb" className="print:hidden">
      <ol className="flex flex-wrap items-center gap-1.5 text-sm text-muted">
        {items.map((c, i) => (
          <li key={`${i}:${c.label}`} className="flex items-center gap-1.5">
            {i > 0 && <ChevronRight aria-hidden="true" className="size-4 text-faint" />}
            {i === items.length - 1
              ? <span aria-current="page" className="font-medium text-strong">{c.label}</span>
              : c.href ? <Link href={c.href} className="hover:text-strong hover:underline">{c.label}</Link> : <span>{c.label}</span>}
          </li>
        ))}
      </ol>
    </nav>
  );
}

const TILE = {
  brand: "bg-brand-soft text-brand-text",
  wait: "bg-wait-bg text-wait",
  fail: "bg-fail-bg text-fail",
  ok: "bg-ok-bg text-ok",
  neutral: "bg-sunken text-muted",
} as const;
const TILE_SIZE = {
  sm: ["size-8 rounded-lg", "size-4"],
  md: ["size-10 rounded-[10px]", "size-5"],
  lg: ["size-12 rounded-xl", "size-6"],
  xl: ["size-14 rounded-[14px]", "size-7"],
} as const;

export function IconTile({ icon: Icon, tone = "brand", size = "md" }: { icon: LucideIcon; tone?: keyof typeof TILE; size?: keyof typeof TILE_SIZE }) {
  const [box, glyph] = TILE_SIZE[size];
  return (
    <span className={`inline-flex shrink-0 items-center justify-center ${box} ${TILE[tone]}`}>
      <Icon aria-hidden="true" className={glyph} strokeWidth={1.75} />
    </span>
  );
}

const PACK_ICONS: Record<string, LucideIcon> = { sop: FileText, tpl: Briefcase, aud: ClipboardCheck, trn: GraduationCap };
export const packIcon = (kind: string): LucideIcon => PACK_ICONS[kind] ?? FileText;

export function LibraryHeader({ title, meta, icon, actions, children }: {
  title: string; meta?: React.ReactNode; icon?: LucideIcon; actions?: React.ReactNode; children?: React.ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-start justify-between gap-4">
      {icon && <IconTile icon={icon} size="lg" />}
      <div className="flex min-w-0 flex-[1_1_26rem] flex-col gap-1.5">
        <h1>{title}</h1>
        {meta && <div className="flex flex-wrap items-center gap-2 text-sm text-muted">{meta}</div>}
        {children && <p className="max-w-2xl text-base leading-relaxed text-muted">{children}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-3">{actions}</div>}
    </header>
  );
}

export const STATE_ICON: Record<RegionState, LucideIcon> = { in_review: Clock, approved: CircleCheck, changes_requested: CircleAlert };
export const STATE_CHIP: Record<RegionState, string> = {
  in_review: "bg-wait-bg text-wait-text",
  approved: "bg-ok-bg text-ok-text",
  changes_requested: "bg-fail-bg text-fail-text",
};
export const STATE_TILE: Record<RegionState, string> = {
  in_review: "border-wait/25 bg-wait-bg/60 text-wait-text",
  approved: "border-ok/25 bg-ok-bg/60 text-ok-text",
  changes_requested: "border-fail/25 bg-fail-bg/60 text-fail-text",
};

export function StateChip({ state, region, short = false }: { state: RegionState; region?: string; short?: boolean }) {
  const Icon = STATE_ICON[state];
  return (
    <span className={`inline-flex h-6 items-center gap-1 whitespace-nowrap rounded-full px-2 text-xs font-semibold ${STATE_CHIP[state]}`}>
      <Icon aria-hidden="true" className="size-3.5" />
      {region && <span>{region === "ALL" ? "All regions" : region} ·</span>}
      {short ? STATE_SHORT[state] : STATE_TEXT[state]}
    </span>
  );
}

export function RegionBadge({ region, className = "bg-sunken" }: { region: string; className?: string }) {
  return (
    <span title={REGION_NAME[region] ?? region}
      className={`inline-flex size-9 shrink-0 items-center justify-center rounded-full text-xs font-semibold text-strong ${className}`}>
      {region === "ALL" ? "All" : region}
    </span>
  );
}

export function Chip({ children, className = "bg-sunken text-strong" }: { children: React.ReactNode; className?: string }) {
  return <span className={`inline-flex h-6 items-center gap-1 whitespace-nowrap rounded-full px-2 text-xs font-medium ${className}`}>{children}</span>;
}

export function Dot() {
  return <span aria-hidden="true" className="size-[3px] rounded-full bg-faint" />;
}

export function initials(name: string) {
  return name.split(/\s+/).filter(Boolean).slice(0, 2).map((w) => w[0]?.toUpperCase()).join("");
}
