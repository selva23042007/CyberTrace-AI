import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, ArrowLeft, Download, FileText, ShieldCheck } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { reportsApi } from "@/features/reports/reportsApi";
import { ApiClientError } from "@/lib/api-client";

export function ReportsPage() {
  const { caseId = "" } = useParams<{ caseId: string }>();
  const { accessToken, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [reportType, setReportType] = useState("pdf");
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const listQuery = useQuery({
    queryKey: ["cases", caseId, "reports"],
    queryFn: async () => (await reportsApi.listByCase(caseId)).data,
    enabled: Boolean(caseId),
  });

  const createGenMutation = useMutation({
    mutationFn: async () => {
      const created = await reportsApi.create(caseId, reportType);
      return reportsApi.generate(created.data.id);
    },
    onSuccess: (res) => {
      setErrorMsg(null);
      setStatusMsg(`Generated ${res.data.report_type.toUpperCase()} report (SHA-256 recorded).`);
      queryClient.invalidateQueries({ queryKey: ["cases", caseId, "reports"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Report generation failed.");
    },
  });

  const bundleMutation = useMutation({
    mutationFn: () => reportsApi.createBundle(caseId),
    onSuccess: (res) => {
      setErrorMsg(null);
      setStatusMsg(
        `Evidence bundle generated with ${res.data.manifest.files.length} manifest entries.`,
      );
      queryClient.invalidateQueries({ queryKey: ["cases", caseId, "reports"] });
    },
    onError: (err) => {
      setErrorMsg(err instanceof ApiClientError ? err.message : "Bundle generation failed.");
    },
  });

  const verifyMutation = useMutation({
    mutationFn: (id: string) => reportsApi.verify(id),
    onSuccess: (res) => {
      setStatusMsg(`Integrity verification status: ${res.data.status.toUpperCase()}`);
    },
  });

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <Link
            to={`/cases/${caseId}`}
            className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-cyan-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Back to Case
          </Link>
          <h1 className="mt-1 flex items-center gap-2 text-2xl font-semibold text-white">
            <FileText className="h-6 w-6 text-cyan-400" aria-hidden="true" />
            Reports & Evidence Bundles
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Generated strictly from persisted PostgreSQL records using open-source ReportLab &
            OpenPyXL.
          </p>
        </div>
      </div>

      {statusMsg && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-950/30 px-4 py-2 text-xs text-emerald-100">
          {statusMsg}
        </div>
      )}
      {errorMsg && <ErrorBanner title="Export Error" message={errorMsg} />}

      <SurfaceCard title="Generate New Export" subtitle="All exports include SHA-256 verification">
        <div className="flex flex-wrap items-center gap-3 text-xs">
          <select
            aria-label="Report format"
            value={reportType}
            onChange={(e) => setReportType(e.target.value)}
            className="rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
          >
            <option value="pdf">Complete Report (PDF)</option>
            <option value="xlsx">Full Case Workbook (XLSX - 10 sheets)</option>
            <option value="csv_indicators">Indicators (CSV)</option>
            <option value="csv_conversations">Conversations (CSV)</option>
            <option value="csv_messages">Messages (CSV)</option>
            <option value="csv_correlations">Correlations (CSV)</option>
            <option value="csv_evidence">Evidence Inventory (CSV)</option>
            <option value="csv_audit">Audit History (CSV)</option>
          </select>
          {hasPermission("reports.generate") && (
            <button
              type="button"
              disabled={createGenMutation.isPending}
              onClick={() => createGenMutation.mutate()}
              className="rounded-lg bg-cyan-500 px-3.5 py-2 font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
            >
              {createGenMutation.isPending ? "Generating..." : "Generate Report"}
            </button>
          )}
          {hasPermission("evidence.export") && (
            <button
              type="button"
              disabled={bundleMutation.isPending}
              onClick={() => bundleMutation.mutate()}
              className="inline-flex items-center gap-1.5 rounded-lg border border-violet-500/40 bg-violet-500/10 px-3.5 py-2 font-medium text-violet-200 disabled:opacity-50"
            >
              <Archive className="h-3.5 w-3.5" />
              {bundleMutation.isPending ? "Bundling..." : "Build ZIP Evidence Bundle"}
            </button>
          )}
        </div>
      </SurfaceCard>

      <SurfaceCard title="Report & Bundle History">
        <div className="space-y-2 text-xs">
          {listQuery.data?.items.map((r) => (
            <div
              key={r.id}
              className="flex flex-col gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3 sm:flex-row sm:items-center sm:justify-between"
            >
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-cyan-300">{r.report_type}</span>
                  <StatusBadge tone={r.report_status === "ready" ? "emerald" : "amber"}>
                    {r.report_status.toUpperCase()}
                  </StatusBadge>
                </div>
                <p className="mt-1 font-mono text-[10px] text-slate-400">
                  SHA-256: {r.sha256_hash ?? "pending"}
                </p>
              </div>
              <div className="flex gap-2">
                {r.report_status === "ready" && (
                  <>
                    <button
                      type="button"
                      onClick={() => verifyMutation.mutate(r.id)}
                      className="inline-flex items-center gap-1 rounded border border-emerald-500/40 px-2.5 py-1 text-[11px] text-emerald-200"
                    >
                      <ShieldCheck className="h-3.5 w-3.5" /> Verify
                    </button>
                    <button
                      type="button"
                      onClick={() => reportsApi.download(r.id, r.report_type, accessToken)}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </>
                )}
              </div>
            </div>
          ))}
          {listQuery.data?.items.length === 0 && (
            <p className="text-slate-500">No reports generated for this case yet.</p>
          )}
        </div>
      </SurfaceCard>
    </div>
  );
}
