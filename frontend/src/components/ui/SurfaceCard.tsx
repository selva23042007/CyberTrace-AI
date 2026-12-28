import type { ReactNode } from "react";

interface SurfaceCardProps {
  title?: string;
  subtitle?: string;
  action?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function SurfaceCard({
  title,
  subtitle,
  action,
  children,
  className = "",
}: SurfaceCardProps) {
  return (
    <section
      className={`rounded-xl border border-slate-800/90 bg-slate-900/70 p-5 shadow-sm backdrop-blur ${className}`}
    >
      {(title || subtitle || action) && (
        <header className="mb-4 flex items-start justify-between gap-4">
          <div>
            {title && (
              <h2 className="text-sm font-semibold tracking-wide text-slate-100">{title}</h2>
            )}
            {subtitle && <p className="mt-1 text-xs text-slate-400">{subtitle}</p>}
          </div>
          {action && <div className="shrink-0">{action}</div>}
        </header>
      )}
      {children}
    </section>
  );
}
