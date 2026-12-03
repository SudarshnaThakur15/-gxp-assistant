import { Pencil } from "lucide-react";

import { Spinner } from "@/components/pending";

// Building blocks of the drafting questions: a question card (with the input to answer it), the answer
// given, option chips and the "checking" note. Shared by the SOW and SOP drafting screens so both read
// the same way.

export type By = "client" | "consultant";

export function Assistant({ children, id, className = "" }: { children: React.ReactNode; id?: string; className?: string }) {
  return (
    <div id={id} className={`scroll-mt-24 flex max-w-[44rem] flex-col gap-2 rounded-card border border-line bg-card px-5 py-4 text-base text-body motion-safe:animate-fade-in ${className}`}>
      {children}
    </div>
  );
}

// The answer given, under its question. Who gave it is shown only when it was not PQP (the usual case).
export function User({ children, onChange, by }: { children: React.ReactNode; onChange?: () => void; by?: By | null }) {
  return (
    <div className="flex max-w-[44rem] flex-wrap items-start justify-between gap-x-4 gap-y-1 rounded-lg bg-sunken px-4 py-2.5">
      <div className="min-w-0 whitespace-pre-line text-base font-medium text-strong">{children}</div>
      {(onChange || by === "client") && (
        <p className="flex items-center gap-3 text-xs text-muted">
          {by === "client" && <span className="rounded-full bg-brand-soft px-2 py-0.5 font-semibold text-brand-text">Given by the client</span>}
          {onChange && (
            <button type="button" onClick={onChange} className="inline-flex min-h-8 items-center gap-1 font-semibold text-brand-text hover:underline">
              <Pencil aria-hidden className="size-3" /> Change
            </button>
          )}
        </p>
      )}
    </div>
  );
}

export function Chips<T extends string>({ options, chosen, onPick, disabled, label }: {
  options: { key: T; label: string; note?: string }[];
  chosen?: T | null;
  onPick: (key: T) => void;
  disabled?: boolean;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="flex flex-wrap gap-2">
      {options.map((o) => (
        <button key={o.key} type="button" disabled={disabled} aria-pressed={chosen === o.key} onClick={() => onPick(o.key)}
          className={`min-h-11 rounded-lg px-3.5 py-2 text-left text-sm ring-1 ring-inset motion-safe:transition-colors disabled:cursor-default ${chosen === o.key
            ? "bg-brand-soft font-semibold text-brand-text ring-brand"
            : "text-strong ring-line-control hover:bg-brand-soft hover:ring-brand disabled:opacity-60 disabled:hover:bg-transparent"}`}>
          <span className="block font-semibold">{o.label}</span>
          {o.note && <span className="mt-0.5 block text-xs font-normal text-muted">{o.note}</span>}
        </button>
      ))}
    </div>
  );
}

export function Typing({ text = "Checking the draft" }: { text?: string }) {
  return (
    <div role="status" className="flex w-fit items-center gap-2 px-1 py-1 text-sm text-muted">
      <Spinner className="size-4 text-brand" /> {text}…
    </div>
  );
}

export function ByToggle({ by, onBy }: { by: By; onBy: (by: By) => void }) {
  return (
    <div role="radiogroup" aria-label="Who is giving the answers" className="flex flex-wrap items-center gap-1.5 text-xs text-muted">
      Answers given by
      {(["consultant", "client"] as const).map((who) => (
        <button key={who} type="button" role="radio" aria-checked={by === who} onClick={() => onBy(who)}
          className={`rounded-md px-2 py-1 font-semibold ${by === who ? "bg-brand-soft text-brand-text ring-1 ring-brand/30" : "hover:bg-sunken"}`}>
          {who === "client" ? "the client" : "a PQP consultant"}
        </button>
      ))}
    </div>
  );
}

export function Actions({ children }: { children: React.ReactNode }) {
  return <div className="mt-1 flex flex-wrap items-center gap-2">{children}</div>;
}

export const primary = "inline-flex min-h-10 items-center justify-center rounded-full action-primary px-4 py-2 text-sm font-semibold disabled:cursor-not-allowed";
export const secondary = "inline-flex min-h-10 items-center justify-center rounded-lg border border-line-control bg-card px-4 py-2 text-sm font-semibold text-strong hover:bg-page disabled:opacity-50";

// Bring the newest turn into view after the person acts (never on the first render).
export function reveal(id: string) {
  requestAnimationFrame(() => {
    const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    document.getElementById(id)?.scrollIntoView({ block: "nearest", behavior: reduce ? "auto" : "smooth" });
  });
}
