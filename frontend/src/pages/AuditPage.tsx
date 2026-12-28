import { useState } from "react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuditLogs } from "@/features/audit/useAuditLogs";
import { ApiClientError } from "@/lib/api-client";

export function AuditPage() {
  const [page, setPage] = useState(1);
  const auditQuery = useAuditLogs(page, 20);

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
          Accountability
        </p>
        <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">Audit Trail</h1>
        <p className="mt-1 text-sm text-slate-400">
          Append-only security event stream requiring the{" "}
          <code className="font-mono text-slate-300">audit:read</code> permission.
        </p>
      </div>

      <SurfaceCard>
        {auditQuery.isLoading && (
          <p className="text-xs text-slate-400">Loading audit events...</p>
        )}

        {auditQuery.isError && (
          <ErrorBanner
            title={
              auditQuery.error instanceof ApiClientError && auditQuery.error.status === 403
                ? "Permission denied"
                : "Could not retrieve audit logs"
            }
            message={
              auditQuery.error instanceof ApiClientError
                ? auditQuery.error.message
                : "Unexpected error querying audit events."
            }
            requestId={
              auditQuery.error instanceof ApiClientError ? auditQuery.error.requestId : null
            }
            onRetry={
              auditQuery.error instanceof ApiClientError && auditQuery.error.status === 403
                ? undefined
                : () => auditQuery.refetch()
            }
          />
        )}

        {auditQuery.data && (
          <div className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-4">Timestamp</th>
                    <th className="py-2 pr-4">Action</th>
                    <th className="py-2 pr-4">Outcome</th>
                    <th className="py-2 pr-4">Actor</th>
                    <th className="py-2 pr-4">Request ID</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {auditQuery.data.items.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-500">
                        No audit events recorded yet.
                      </td>
                    </tr>
                  ) : (
                    auditQuery.data.items.map((item) => (
                      <tr key={item.id} className="hover:bg-slate-800/30">
                        <td className="whitespace-nowrap py-2.5 pr-4 font-mono text-slate-300">
                          {new Date(item.created_at).toLocaleString()}
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-slate-100">{item.action}</td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge tone={item.outcome === "success" ? "emerald" : "rose"}>
                            {item.outcome.toUpperCase()}
                          </StatusBadge>
                        </td>
                        <td className="py-2.5 pr-4 text-slate-300">
                          {item.actor_email ?? "system"}
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-[11px] text-slate-500">
                          {item.request_id ?? "—"}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
              <span>
                Page {auditQuery.data.pagination.page} of{" "}
                {auditQuery.data.pagination.total_pages} ({auditQuery.data.pagination.total}{" "}
                events)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded-md border border-slate-700 px-3 py-1 transition hover:bg-slate-800 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= auditQuery.data.pagination.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-md border border-slate-700 px-3 py-1 transition hover:bg-slate-800 disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          </div>
        )}
      </SurfaceCard>
    </div>
  );
}
