import { Link } from "react-router-dom";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { useReadiness } from "@/features/health/useReadiness";

export function DashboardPage() {
  const { user } = useAuth();
  const readiness = useReadiness();

  if (!user) return null;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
            Investigator Workspace
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">
            Welcome, {user.full_name}
          </h1>
        </div>
        <div className="flex flex-wrap gap-2">
          <Link
            to="/modules"
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
          >
            View Module Matrix
          </Link>
          <Link
            to="/audit"
            className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:bg-slate-800"
          >
            Inspect Audit Trail
          </Link>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <SurfaceCard title="Active Session Identity" subtitle="Loaded from GET /api/v1/auth/me">
          <dl className="space-y-3 text-xs">
            <div className="flex justify-between gap-4 border-b border-slate-800 pb-2">
              <dt className="text-slate-400">Operator ID</dt>
              <dd className="font-mono text-slate-200">{user.id}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-slate-800 pb-2">
              <dt className="text-slate-400">Email</dt>
              <dd className="text-slate-200">{user.email}</dd>
            </div>
            <div className="flex justify-between gap-4 border-b border-slate-800 pb-2">
              <dt className="text-slate-400">Assigned Roles</dt>
              <dd className="flex flex-wrap justify-end gap-1.5">
                {user.roles.map((role) => (
                  <StatusBadge key={role} tone="cyan">
                    {role}
                  </StatusBadge>
                ))}
              </dd>
            </div>
            <div className="flex justify-between gap-4">
              <dt className="text-slate-400">Last Login</dt>
              <dd className="font-mono text-slate-300">
                {user.last_login_at ? new Date(user.last_login_at).toLocaleString() : "First session"}
              </dd>
            </div>
          </dl>
        </SurfaceCard>

        <SurfaceCard
          title="Effective RBAC Permissions"
          subtitle={`${user.permissions.length} permission grant(s) resolved server-side`}
        >
          <div className="flex flex-wrap gap-2">
            {user.permissions.map((permission) => (
              <StatusBadge key={permission} tone="slate">
                {permission}
              </StatusBadge>
            ))}
          </div>
        </SurfaceCard>
      </div>

      <SurfaceCard
        title="Operational Dependencies"
        subtitle="Real readiness snapshot from backend service"
      >
        {readiness.data ? (
          <div className="grid gap-3 md:grid-cols-3">
            {Object.entries(readiness.data.checks).map(([key, check]) => (
              <div key={key} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-mono text-xs text-slate-200">{key}</span>
                  <StatusBadge
                    tone={
                      check.status === "ok"
                        ? "emerald"
                        : check.status === "error"
                          ? "rose"
                          : "amber"
                    }
                  >
                    {check.status.toUpperCase()}
                  </StatusBadge>
                </div>
                <p className="mt-1.5 text-xs text-slate-400">{check.detail}</p>
              </div>
            ))}
          </div>
        ) : (
          <p className="text-xs text-slate-400">Loading operational readiness...</p>
        )}
      </SurfaceCard>
    </div>
  );
}
