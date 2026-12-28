import type { ReactNode } from "react";

type BadgeTone = "emerald" | "cyan" | "amber" | "rose" | "slate";

const TONE_CLASSES: Record<BadgeTone, string> = {
  emerald: "border-emerald-500/30 bg-emerald-500/10 text-emerald-300",
  cyan: "border-cyan-500/30 bg-cyan-500/10 text-cyan-300",
  amber: "border-amber-500/30 bg-amber-500/10 text-amber-300",
  rose: "border-rose-500/30 bg-rose-500/10 text-rose-300",
  slate: "border-slate-700 bg-slate-800/70 text-slate-300",
};

interface StatusBadgeProps {
  tone: BadgeTone;
  children: ReactNode;
}

export function StatusBadge({ tone, children }: StatusBadgeProps) {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 font-mono text-xs font-medium tracking-tight ${TONE_CLASSES[tone]}`}
    >
      {children}
    </span>
  );
}
