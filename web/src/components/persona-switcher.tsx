"use client";

import { Check, ChevronsUpDown } from "lucide-react";
import { useId, useRef, useState, useTransition } from "react";

import { switchPersona } from "@/app/actions";
import { Overlay, Spinner, TopBar } from "@/components/pending";
import type { Persona } from "@/lib/api";

const ROLE = { qa_analyst: "Consultant", qa_manager: "QP reviewer", auditor: "Auditor", team_member: "Team member" } as const;

export function PersonaSwitcher({ personas, current }: { personas: Persona[]; current: Persona }) {
  const id = useId();
  const popover = useRef<HTMLDivElement>(null);
  const [pending, startTransition] = useTransition();
  const [target, setTarget] = useState<Persona | null>(null);
  const initials = current.name.trim().split(/\s+/).slice(0, 2).map((name) => name[0]).join("").toUpperCase();
  const scope = current.teams.length
    ? `Answers for ${current.teams.map((team) => team.name).join(", ")}`
    : current.clients.join(" · ");

  function choose(persona: Persona) {
    if (pending) return;
    popover.current?.hidePopover();
    if (persona.id === current.id) return;
    setTarget(persona);
    const { pathname, search, hash } = window.location;
    startTransition(() => switchPersona(persona.id, pathname + search + hash));
  }

  return (
    <>
      <button type="button" popoverTarget={id} disabled={pending}
        aria-label={`Switch demo role. Current role: ${current.name}, ${ROLE[current.role]}`} title="Switch demo role"
        className="flex w-full min-w-0 items-center gap-2.5 rounded-lg px-1.5 py-1.5 text-left text-nav-text hover:bg-nav-hover motion-safe:transition-colors disabled:opacity-60">
        <span aria-hidden="true" className="grid size-8 shrink-0 place-items-center rounded-full bg-brand-tint text-xs font-semibold text-ink">
          {initials}
        </span>
        <span className="min-w-0 flex-1 group-data-[collapsed=true]/sidebar:hidden">
          <span className="block truncate text-sm font-semibold">{current.name}</span>
          <span className="block truncate text-xs text-nav-muted">{ROLE[current.role]}</span>
        </span>
        <ChevronsUpDown aria-hidden="true" className="size-4 shrink-0 text-nav-muted group-data-[collapsed=true]/sidebar:hidden" />
      </button>
      <div id={id} ref={popover} popover="auto" aria-label="Demo roles"
        className="fixed inset-auto bottom-3 left-3 m-0 max-h-[min(24rem,calc(100dvh-6rem))] w-[min(19rem,calc(100vw-1.5rem))] overflow-y-auto rounded-card border border-line bg-card p-2 text-body shadow-lift lg:bottom-17">
        <div className="border-b border-line-soft px-3 pb-2 pt-1">
          <p className="text-sm font-semibold text-strong">Switch demo role</p>
          {scope && <p className="mt-0.5 text-xs text-muted">{scope}</p>}
        </div>
        <ul className="mt-1 space-y-0.5">
          {personas.map((persona) => {
            const selected = persona.id === current.id;
            return (
              <li key={persona.id}>
                <button type="button" onClick={() => choose(persona)} aria-current={selected ? "true" : undefined}
                  disabled={pending}
                  className={`flex w-full items-center justify-between gap-2 rounded-lg px-3 py-2 text-left ${selected ? "bg-brand-soft text-brand-text" : "hover:bg-page"}`}>
                  <span className="min-w-0">
                    <span className="block text-sm font-medium">{persona.name}</span>
                    <span className="block text-xs text-muted">{ROLE[persona.role]}</span>
                  </span>
                  {selected && <Check aria-hidden="true" className="size-4 shrink-0" />}
                </button>
              </li>
            );
          })}
        </ul>
      </div>
      {pending && target && (
        <>
          <TopBar />
          <Overlay>
            <div role="status" aria-live="polite"
              className="fixed inset-0 z-40 flex items-center justify-center bg-page/60 backdrop-blur-[2px] motion-safe:animate-fade-in">
              <div className="flex items-center gap-3 rounded-card border border-line bg-card px-5 py-4 text-strong shadow-lift">
                <Spinner className="size-5 text-brand" />
                <div>
                  <p className="font-semibold">Switching to {target.name}</p>
                  <p className="text-sm text-muted">Loading the {ROLE[target.role]} workspace…</p>
                </div>
              </div>
            </div>
          </Overlay>
        </>
      )}
    </>
  );
}
