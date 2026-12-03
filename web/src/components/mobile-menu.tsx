"use client";

import { Menu, X } from "lucide-react";
import { useId, useRef, useState } from "react";

export function MobileMenu({ brand, who, children }: { brand: React.ReactNode; who: string; children: React.ReactNode }) {
  const [open, setOpen] = useState(false);
  const panel = useId();
  const toggle = useRef<HTMLButtonElement>(null);

  return (
    <div className="lg:hidden" onKeyDown={(event) => {
      if (open && event.key === "Escape" && !event.currentTarget.querySelector(":popover-open")) {
        setOpen(false);
        toggle.current?.focus();
      }
    }}>
      <div className="flex items-center justify-between gap-3 px-4 py-3">
        {brand}
        <div className="flex items-center gap-3">
          <span className="hidden text-sm text-nav-muted sm:inline">{who}</span>
          <button ref={toggle} type="button" onClick={() => setOpen(!open)} aria-expanded={open} aria-controls={panel}
            className="inline-flex items-center gap-1.5 rounded-lg border border-nav-line px-3.5 py-1.5 text-sm font-semibold text-nav-text hover:bg-nav-hover motion-safe:transition-colors">
            {open ? <X aria-hidden="true" className="size-4" /> : <Menu aria-hidden="true" className="size-4" />}
            {open ? "Close" : "Menu"}
          </button>
        </div>
      </div>
      <div id={panel} inert={!open} className={`workspace-mobile-panel grid ${open ? "grid-rows-[1fr] opacity-100" : "grid-rows-[0fr] opacity-0"}`}>
        <div className="min-h-0 overflow-hidden">
          <div className="flex flex-col gap-5 border-t border-nav-line px-4 pb-6 pt-4" onClick={(event) => {
            if (event.target instanceof Element && event.target.closest("a")) {
              setOpen(false);
              toggle.current?.focus();
            }
          }}>
            {children}
          </div>
        </div>
      </div>
    </div>
  );
}
