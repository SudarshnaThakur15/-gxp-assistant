"use client";

import { ClipboardCheck, X } from "lucide-react";
import { useId, useRef, type ReactNode } from "react";

export function ReviewDecision({ children }: { children: ReactNode }) {
  const dialog = useRef<HTMLDialogElement>(null);
  const title = useId();

  return (
    <div className="sticky bottom-3 z-10 flex justify-end print:hidden">
      <button type="button" aria-haspopup="dialog" onClick={() => dialog.current?.showModal()}
        className="inline-flex items-center gap-2 rounded-full action-primary px-5 py-3 text-sm font-semibold shadow-lift motion-safe:active:scale-[0.98]">
        <ClipboardCheck aria-hidden="true" className="size-4" />
        Review decision
      </button>
      <dialog ref={dialog} aria-labelledby={title}
        className="fixed inset-0 m-auto max-h-[calc(100dvh-2rem)] w-[calc(100%-2rem)] max-w-lg overflow-auto rounded-card border border-line bg-card p-5 text-body shadow-lift backdrop:bg-ink/50 sm:p-6">
        <div className="mb-4 flex items-center justify-between gap-3">
          <h2 id={title} className="text-strong">Sign your review</h2>
          <button type="button" onClick={() => dialog.current?.close()}
            className="inline-flex items-center gap-1.5 rounded-md px-3 py-2 text-sm font-semibold text-brand-text hover:bg-brand-soft">
            <X aria-hidden="true" className="size-4" />
            Close
          </button>
        </div>
        {children}
      </dialog>
    </div>
  );
}
