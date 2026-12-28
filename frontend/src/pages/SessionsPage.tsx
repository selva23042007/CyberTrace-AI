import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { LogOut, ShieldAlert } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { apiRequest, ApiClientError } from "@/lib/api-client";
import type { SessionSummary } from "@/types/api";

export function SessionsPage() {
  const queryClient = useQueryClient();

  const sessionsQuery = useQuery({
    queryKey: ["auth", "sessions"],
    queryFn: async () => {
      const res = await apiRequest<SessionSummary[]>("/auth/sessions");
      return res.data;
    },
  });

  const revokeOne = useMutation({
    mutationFn: (sessionId: string) =>
      apiRequest<{ status: string }>(`/auth/sessions/${sessionId}`, { method: "DELETE" }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
    },
  });

  const revokeOthers = useMutation({
    mutationFn: () =>
      apiRequest<{ revoked_sessions: number }>("/auth/logout-all?keep_current=true", {
        method: "POST",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["auth", "sessions"] });
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
            Session Security
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">
            Active Sessions
          </h1>
          <p className="mt-1 text-sm text-slate-400">
            Persistent rotating refresh-token sessions bound to your operator account.
          </p>
        </div>
        <button
          type="button"
          disabled={revokeOthers.isPending}
          onClick={() => revokeOthers.mutate()}
          className="inline-flex items-center gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-1.5 text-xs font-medium text-amber-200 transition hover:bg-amber-500/20 disabled:opacity-50"
        >
          <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
          Revoke All Other Sessions
        </button>
      </div>

      <SurfaceCard>
        {sessionsQuery.isLoading && (
          <p className="text-xs text-slate-400">Loading active sessions...</p>
        )}

        {sessionsQuery.isError && (
          <ErrorBanner
            message={
              sessionsQuery.error instanceof ApiClientError
                ? sessionsQuery.error.message
                : "Could not load active sessions."
            }
            requestId={
              sessionsQuery.error instanceof ApiClientError
                ? sessionsQuery.error.requestId
                : null
            }
            onRetry={() => sessionsQuery.refetch()}
          />
        )}

        {sessionsQuery.data && (
          <div className="space-y-3">
            {sessionsQuery.data.length === 0 ? (
              <p className="text-xs text-slate-500">No active sessions found.</p>
            ) : (
              sessionsQuery.data.map((session) => (
                <div
                  key={session.id}
                  className="flex flex-col gap-3 rounded-lg border border-slate-800 bg-slate-950/70 p-4 sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="space-y-1 text-xs">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono text-slate-200">{session.id}</span>
                      {session.is_current && <StatusBadge tone="emerald">CURRENT</StatusBadge>}
                    </div>
                    <p className="text-slate-400">
                      IP: <span className="font-mono">{session.ip_address ?? "unknown"}</span> ·
                      Last active: {new Date(session.last_activity_at).toLocaleString()}
                    </p>
                    <p className="truncate text-[11px] text-slate-500">
                      Expires: {new Date(session.expires_at).toLocaleString()}
                      {session.user_agent ? ` · ${session.user_agent}` : ""}
                    </p>
                  </div>

                  {!session.is_current && (
                    <button
                      type="button"
                      disabled={revokeOne.isPending}
                      onClick={() => revokeOne.mutate(session.id)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3 py-1.5 text-xs font-medium text-rose-200 transition hover:bg-rose-500/20 disabled:opacity-50"
                    >
                      <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                      Revoke
                    </button>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}
