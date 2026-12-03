"use client";

import { ArrowUp, ArrowUpLeft } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState, useTransition } from "react";

import { askQuestion } from "@/app/actions";
import { Spinner, TopBar } from "@/components/pending";

const SUGGESTIONS = [
  { text: "How long is batch documentation for an investigational medicinal product kept?", label: "Find a requirement" },
  { text: "Who must approve a change that affects certification?", label: "See QP review" },
  { text: "Can batch BLF-26-004 be certified?", label: "See a decision reserved for the QP" },
];

// The question box. In a chat, what you type is a follow-up: it is read with the chat's earlier questions.
export function Composer({ chatId, showSuggestions, onAsk }: {
  chatId: string | null;
  showSuggestions: boolean;
  onAsk?: (question: string | null) => void; // the question being checked; null once it failed
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, startTransition] = useTransition();
  const router = useRouter();

  function send() {
    const question = text.trim();
    if (question.length < 3 || busy) return;
    setText("");
    setError(null);
    onAsk?.(question);
    startTransition(async () => {
      const res = await askQuestion(question, chatId);
      if (res.error !== undefined) {
        setError(res.error);
        setText(question);
        onAsk?.(null);
        return;
      }
      startTransition(() => router.push(`/c/${res.chatId}#run-${res.seq}`));
    });
  }

  return (
    <div className="flex flex-col gap-3">
      {busy && <TopBar />}
      <form onSubmit={(e) => { e.preventDefault(); send(); }}
        className={`rounded-card border border-line bg-card focus-within:border-brand ${chatId ? "p-2" : "p-4 shadow-lift sm:p-5"}`}>
        {error && !busy && <p role="alert" className="mb-2 rounded-lg bg-fail-bg px-3 py-2 text-sm text-fail-text">{error}</p>}
        <label htmlFor="question" className={chatId ? "sr-only" : "mb-2 block text-sm font-semibold text-strong"}>
          {chatId ? "Your follow-up" : "Your question"}
        </label>
        <div className={chatId ? "flex items-end gap-2" : "flex flex-col gap-3"}>
          <textarea
            id="question"
            name="question"
            rows={chatId ? 1 : 3}
            maxLength={1000}
            value={text}
            disabled={busy}
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                send();
              }
            }}
            placeholder={busy ? "Working on it…" : chatId ? "Ask a follow-up…" : "Ask about a procedure, specification, deviation, or regulation…"}
            className={`min-w-0 text-base text-strong placeholder:text-faint ${chatId
              ? "max-h-40 min-h-11 flex-1 resize-none rounded-lg bg-transparent px-3 py-2.5"
              : "w-full resize-y rounded-md bg-transparent px-1 py-2"
            }`}
          />
          <div className={chatId ? "mb-0.5 shrink-0" : "flex flex-wrap items-center justify-between gap-2 border-t border-line-soft pt-3"}>
            {!chatId && <p className="text-xs text-muted">Enter to send · Shift+Enter for a new line</p>}
            <button type="submit" disabled={busy || text.trim().length < 3}
              className="inline-flex items-center gap-1.5 rounded-full action-primary px-4 py-2.5 text-sm font-semibold disabled:opacity-50">
              {busy ? <Spinner className="size-4" /> : <ArrowUp aria-hidden="true" className="size-4" />}
              {busy ? "Working" : "Ask"}
            </button>
          </div>
        </div>
        {chatId && <p className="px-3 pb-1 pt-1 text-xs text-muted">Follow-ups use the context of this chat.</p>}
      </form>
      {showSuggestions && !busy && (
        <section aria-labelledby="example-questions-heading" className="pt-2">
          <h2 id="example-questions-heading" className="pb-3 text-sm">Example questions</h2>
          <ul className="divide-y divide-line border-y border-line">
            {SUGGESTIONS.map((suggestion) => (
              <li key={suggestion.text}>
                <button type="button" onClick={() => {
                  setText(suggestion.text);
                  document.getElementById("question")?.focus();
                }} className="group flex w-full items-start justify-between gap-3 px-2 py-3 text-left hover:bg-brand-soft motion-safe:transition-colors">
                  <span>
                    <span className="block text-xs font-semibold text-brand-text">{suggestion.label}</span>
                    <span className="mt-0.5 block text-sm text-body">{suggestion.text}</span>
                  </span>
                  <ArrowUpLeft aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-brand-text motion-safe:transition-transform motion-safe:group-hover:-translate-x-0.5 motion-safe:group-hover:-translate-y-0.5" />
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
