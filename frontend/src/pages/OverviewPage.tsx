import { Link } from "react-router-dom";
import { Database, Lock, RefreshCw, ShieldAlert } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { useReadiness } from "@/features/health/useReadiness";
import { ApiClientError } from "@/lib/api-client";

const STATUS_TONES = {
  ok: "emerald",
  unconfigured: "amber",
  degraded: "amber",
  error: "rose",
} as const;

export function OverviewPage() {
  const { isAuthenticated } = useAuth();
  const readiness = useReadiness();

  return (
    <div className="space-y-6">
      <div className="rounded-2xl border border-slate-800/90 bg-gradient-to-br from-slate-900 via-slate-900/90 to-cyan-950/30 p-6 sm:p-8">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div className="max-w-2xl space-y-2">
            <StatusBadge tone="cyan">TASK 01 FOUNDATION</StatusBadge>
            <h1 className="text-2xl font-semibold tracking-tight text-white sm:text-3xl">
              CyberTrace AI Platform Control Plane
            </h1>
            <p className="text-sm leading-relaxed text-slate-300">
              Production-oriented investigation-support foundation built on FastAPI,
              SQLAlchemy 2.x, PostgreSQL, Alembic, and React/TypeScript. All operational
              status below is queried live from the backend API without synthetic placeholder
              metrics.
            </p>
          </div>
          <div className="flex shrink-0 flex-wrap gap-2">
            {isAuthenticated ? (
              <Link
                to="/dashboard"
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
              >
                Open Investigator Dashboard
              </Link>
            ) : (
              <Link
                to="/login"
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
              >
                Operator Sign In
              </Link>
            )}
          </div>
        </div>
      </div>

      <SurfaceCard
        title="Live Backend Readiness"
        subtitle="Real-time status reported by GET /api/v1/health/ready"
        action={
          <button
            type="button"
            onClick={() => readiness.refetch()}
            disabled={readiness.isFetching}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800 disabled:opacity-50"
          >
            <RefreshCw
              className={`h-3.5 w-3.5 ${readiness.isFetching ? "animate-spin" : ""}`}
              aria-hidden="true"
            />
            Refresh
          </button>
        }
      >
        {readiness.isLoading && (
          <p className="text-xs text-slate-400">Checking backend readiness...</p>
        )}

        {readiness.isError && (
          <ErrorBanner
            title="Backend API unreachable"
            message={
              readiness.error instanceof ApiClientError
                ? readiness.error.message
                : "Could not reach /api/v1/health/ready. Ensure the FastAPI service is running."
            }
            requestId={
              readiness.error instanceof ApiClientError ? readiness.error.requestId : null
            }
            onRetry={() => readiness.refetch()}
          />
        )}

        {readiness.data && (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center gap-3 text-xs text-slate-300">
              <StatusBadge tone={readiness.data.status === "ready" ? "emerald" : "rose"}>
                {readiness.data.status.toUpperCase()}
              </StatusBadge>
              <span className="font-mono text-slate-400">
                v{readiness.data.version} · {readiness.data.environment}
              </span>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              {Object.entries(readiness.data.checks).map(([key, check]) => (
                <div
                  key={key}
                  className="rounded-lg border border-slate-800 bg-slate-950/70 p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono text-xs font-medium text-slate-200">{key}</span>
                    <StatusBadge tone={STATUS_TONES[check.status]}>
                      {check.status.toUpperCase()}
                    </StatusBadge>
                  </div>
                  <p className="mt-2 text-xs leading-relaxed text-slate-400">{check.detail}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </SurfaceCard>

      <div className="grid gap-4 md:grid-cols-3">
        <SurfaceCard title="Security Baseline" subtitle="Active in Task 01">
          <div className="flex items-start gap-3 text-xs text-slate-300">
            <Lock className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden="true" />
            <p className="leading-relaxed">
              Argon2id password hashing, JWT access/refresh tokens, RBAC permission guards,
              SHA-256 evidence hashing primitives, strict CORS, and request-ID logging.
            </p>
          </div>
        </SurfaceCard>

        <SurfaceCard title="Database Architecture" subtitle="PostgreSQL + Alembic">
          <div className="flex items-start gap-3 text-xs text-slate-300">
            <Database className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden="true" />
            <p className="leading-relaxed">
              SQLAlchemy 2.x relational models using UUID primary keys, foreign-key
              constraints, composite indexes, and explicit Alembic migrations.
            </p>
          </div>
        </SurfaceCard>

        <SurfaceCard title="Compliance Boundary" subtitle="Controlled Research Only">
          <div className="flex items-start gap-3 text-xs text-slate-300">
            <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
            <p className="leading-relaxed">
              Sandbox-only connector contracts and untrusted-content isolation wrappers. No
              unauthorized access, credential/OTP harvesting, or bypass logic.
            </p>
          </div>
        </SurfaceCard>
      </div>
    </div>
  );
}
