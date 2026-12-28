import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderPlus, Search } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { casesApi } from "@/features/cases/casesApi";
import { ApiClientError } from "@/lib/api-client";
import type { CasePriority, CaseSeverity, CaseStatus } from "@/types/cases";

const STATUS_TONE: Record<string, "emerald" | "cyan" | "amber" | "rose" | "slate"> = {
  draft: "slate",
  open: "cyan",
  under_investigation: "cyan",
  pending_review: "amber",
  on_hold: "amber",
  closed: "emerald",
  archived: "slate",
};

const PRIORITY_TONE: Record<string, "emerald" | "cyan" | "amber" | "rose" | "slate"> = {
  low: "slate",
  medium: "cyan",
  high: "amber",
  critical: "rose",
};

export function CasesPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [page, setPage] = useState(1);
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<CaseStatus | "">("");
  const [priorityFilter, setPriorityFilter] = useState<CasePriority | "">("");
  const [showCreate, setShowCreate] = useState(false);

  const [title, setTitle] = useState("");
  const [caseType, setCaseType] = useState("upi_fraud");
  const [description, setDescription] = useState("");
  const [priority, setPriority] = useState<CasePriority>("medium");
  const [severity, setSeverity] = useState<CaseSeverity>("medium");
  const [createError, setCreateError] = useState<string | null>(null);

  const casesQuery = useQuery({
    queryKey: ["cases", page, search, statusFilter, priorityFilter],
    queryFn: async () => {
      const res = await casesApi.list({
        page,
        page_size: 20,
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        priority: priorityFilter || undefined,
      });
      return res.data;
    },
  });

  const createMutation = useMutation({
    mutationFn: () =>
      casesApi.create({
        title: title.trim(),
        case_type: caseType.trim(),
        description: description.trim(),
        priority,
        severity,
      }),
    onSuccess: () => {
      setShowCreate(false);
      setTitle("");
      setDescription("");
      setCreateError(null);
      queryClient.invalidateQueries({ queryKey: ["cases"] });
    },
    onError: (err) => {
      setCreateError(err instanceof ApiClientError ? err.message : "Failed to create case.");
    },
  });

  const handleCreate = (e: FormEvent) => {
    e.preventDefault();
    if (title.trim().length < 3) {
      setCreateError("Title must be at least 3 characters.");
      return;
    }
    createMutation.mutate();
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
            Investigation Workspace
          </p>
          <h1 className="mt-1 text-2xl font-semibold tracking-tight text-white">Cases</h1>
          <p className="mt-1 text-sm text-slate-400">
            Authorized synthetic investigation cases scoped by RBAC and membership.
          </p>
        </div>
        {hasPermission("cases.create") && (
          <button
            type="button"
            onClick={() => setShowCreate((prev) => !prev)}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
          >
            <FolderPlus className="h-4 w-4" aria-hidden="true" />
            {showCreate ? "Cancel" : "New Case"}
          </button>
        )}
      </div>

      {showCreate && (
        <SurfaceCard title="Create Investigation Case" subtitle="Generates atomic CYB-YYYY-XXXXXX reference">
          <form onSubmit={handleCreate} className="grid gap-4 md:grid-cols-2">
            {createError && (
              <div className="md:col-span-2">
                <ErrorBanner title="Could not create case" message={createError} />
              </div>
            )}
            <div>
              <label htmlFor="case-title" className="mb-1 block text-xs text-slate-300">
                Title
              </label>
              <input
                id="case-title"
                required
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Synthetic phishing campaign analysis"
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label htmlFor="case-type" className="mb-1 block text-xs text-slate-300">
                Case Type
              </label>
              <input
                id="case-type"
                required
                value={caseType}
                onChange={(e) => setCaseType(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div>
              <label htmlFor="case-priority" className="mb-1 block text-xs text-slate-300">
                Priority
              </label>
              <select
                id="case-priority"
                value={priority}
                onChange={(e) => setPriority(e.target.value as CasePriority)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              >
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div>
              <label htmlFor="case-severity" className="mb-1 block text-xs text-slate-300">
                Severity
              </label>
              <select
                id="case-severity"
                value={severity}
                onChange={(e) => setSeverity(e.target.value as CaseSeverity)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              >
                <option value="informational">Informational</option>
                <option value="low">Low</option>
                <option value="medium">Medium</option>
                <option value="high">High</option>
                <option value="critical">Critical</option>
              </select>
            </div>
            <div className="md:col-span-2">
              <label htmlFor="case-desc" className="mb-1 block text-xs text-slate-300">
                Description
              </label>
              <textarea
                id="case-desc"
                rows={3}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
              />
            </div>
            <div className="md:col-span-2">
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
              >
                {createMutation.isPending ? "Creating..." : "Create Case"}
              </button>
            </div>
          </form>
        </SurfaceCard>
      )}

      <SurfaceCard>
        <div className="mb-4 flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px]">
            <Search
              className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-500"
              aria-hidden="true"
            />
            <input
              aria-label="Search cases"
              value={search}
              onChange={(e) => {
                setSearch(e.target.value);
                setPage(1);
              }}
              placeholder="Search reference or title..."
              className="w-full rounded-lg border border-slate-700 bg-slate-950 py-2 pl-9 pr-3 text-xs text-slate-100"
            />
          </div>
          <select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setStatusFilter(e.target.value as CaseStatus | "");
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            <option value="">All statuses</option>
            <option value="draft">Draft</option>
            <option value="open">Open</option>
            <option value="under_investigation">Under Investigation</option>
            <option value="pending_review">Pending Review</option>
            <option value="on_hold">On Hold</option>
            <option value="closed">Closed</option>
            <option value="archived">Archived</option>
          </select>
          <select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => {
              setPriorityFilter(e.target.value as CasePriority | "");
              setPage(1);
            }}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-slate-100"
          >
            <option value="">All priorities</option>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="critical">Critical</option>
          </select>
        </div>

        {casesQuery.isLoading && <p className="text-xs text-slate-400">Loading cases...</p>}
        {casesQuery.isError && (
          <ErrorBanner
            message={
              casesQuery.error instanceof ApiClientError
                ? casesQuery.error.message
                : "Could not load cases."
            }
            onRetry={() => casesQuery.refetch()}
          />
        )}

        {casesQuery.data && (
          <div className="space-y-4">
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-slate-800 text-[11px] uppercase tracking-wider text-slate-400">
                  <tr>
                    <th className="py-2 pr-4">Reference</th>
                    <th className="py-2 pr-4">Title</th>
                    <th className="py-2 pr-4">Status</th>
                    <th className="py-2 pr-4">Priority</th>
                    <th className="py-2 pr-4">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {casesQuery.data.items.length === 0 ? (
                    <tr>
                      <td colSpan={5} className="py-8 text-center text-slate-500">
                        No cases match the current filters.
                      </td>
                    </tr>
                  ) : (
                    casesQuery.data.items.map((item) => (
                      <tr key={item.id} className="hover:bg-slate-800/30">
                        <td className="py-2.5 pr-4 font-mono text-cyan-300">
                          <Link to={`/cases/${item.id}`} className="hover:underline">
                            {item.case_reference}
                          </Link>
                        </td>
                        <td className="py-2.5 pr-4 font-medium text-slate-100">
                          <Link to={`/cases/${item.id}`} className="hover:text-cyan-200">
                            {item.title}
                          </Link>
                        </td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge tone={STATUS_TONE[item.status] ?? "slate"}>
                            {item.status.replace(/_/g, " ").toUpperCase()}
                          </StatusBadge>
                        </td>
                        <td className="py-2.5 pr-4">
                          <StatusBadge tone={PRIORITY_TONE[item.priority] ?? "slate"}>
                            {item.priority.toUpperCase()}
                          </StatusBadge>
                        </td>
                        <td className="py-2.5 pr-4 font-mono text-slate-400">
                          {new Date(item.created_at).toLocaleDateString()}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>

            <div className="flex items-center justify-between border-t border-slate-800 pt-3 text-xs text-slate-400">
              <span>
                Page {casesQuery.data.pagination.page} of{" "}
                {casesQuery.data.pagination.total_pages} ({casesQuery.data.pagination.total} cases)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  className="rounded-md border border-slate-700 px-3 py-1 disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= casesQuery.data.pagination.total_pages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-md border border-slate-700 px-3 py-1 disabled:opacity-40"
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
