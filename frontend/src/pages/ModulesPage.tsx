import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useModules } from "@/features/modules/useModules";
import { ApiClientError } from "@/lib/api-client";

const MODULE_TONES = {
  foundation: "emerald",
  interface_only: "cyan",
  planned: "slate",
} as const;

export function ModulesPage() {
  const modulesQuery = useModules();

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
          Architecture Catalog
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">
          Platform Module Readiness
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Authoritative implementation status across the 15 CyberTrace AI modules served by{" "}
          <code className="font-mono text-slate-300">GET /api/v1/system/modules</code>.
        </p>
      </div>

      {modulesQuery.isLoading && (
        <SurfaceCard>
          <p className="text-xs text-slate-400">Loading module registry...</p>
        </SurfaceCard>
      )}

      {modulesQuery.isError && (
        <ErrorBanner
          message={
            modulesQuery.error instanceof ApiClientError
              ? modulesQuery.error.message
              : "Failed to load platform module registry."
          }
          requestId={
            modulesQuery.error instanceof ApiClientError
              ? modulesQuery.error.requestId
              : null
          }
          onRetry={() => modulesQuery.refetch()}
        />
      )}

      {modulesQuery.data && (
        <div className="grid gap-3 md:grid-cols-2 lg:grid-cols-3">
          {modulesQuery.data.map((mod) => (
            <SurfaceCard key={mod.id} className="flex flex-col justify-between">
              <div>
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-slate-500">
                    M{String(mod.number).padStart(2, "0")}
                  </span>
                  <StatusBadge tone={MODULE_TONES[mod.status]}>
                    {mod.status.replace("_", " ").toUpperCase()}
                  </StatusBadge>
                </div>
                <h2 className="mt-2 text-sm font-semibold text-slate-100">{mod.name}</h2>
                <p className="mt-1.5 text-xs leading-relaxed text-slate-400">{mod.summary}</p>
              </div>
              <p className="mt-4 border-t border-slate-800/80 pt-2.5 font-mono text-[11px] text-slate-500">
                Target: {mod.target_phase}
              </p>
            </SurfaceCard>
          ))}
        </div>
      )}
    </div>
  );
}
