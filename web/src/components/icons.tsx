import { ArrowDown, ArrowLeft, ArrowRight, ArrowUpRight, Check, ChevronDown, X } from "lucide-react";
import type { ReactNode } from "react";

const ARROWS = { down: ArrowDown, left: ArrowLeft, right: ArrowRight, external: ArrowUpRight };

export function LinkArrow({ direction = "right" }: { direction?: keyof typeof ARROWS }) {
  const Icon = ARROWS[direction];
  return <Icon aria-hidden="true" className="inline-block size-3.5 shrink-0 align-[-0.15em]" />;
}

export function DisclosureSummary({ children, className = "" }: { children: ReactNode; className?: string }) {
  return (
    <summary className={`disclosure-summary cursor-pointer ${className}`}>
      <span>{children}</span>
      <ChevronDown aria-hidden="true" className="disclosure-chevron size-4 shrink-0" />
    </summary>
  );
}

export function CheckResultIcon({ passed, label }: { passed: boolean; label?: string }) {
  const Icon = passed ? Check : X;
  return (
    <Icon role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}
      className={`inline-block size-4 shrink-0 align-[-0.16em] ${passed ? "text-ok-text" : "text-fail-text"}`} />
  );
}
