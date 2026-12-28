import { apiRequest } from "@/lib/api-client";
import { env } from "@/lib/env";

export interface ReportItem {
  id: string;
  case_id: string;
  report_type: string;
  report_status: string;
  sha256_hash: string | null;
  generated_by: string | null;
  generated_at: string;
}

export const reportsApi = {
  listByCase(caseId: string) {
    return apiRequest<{
      items: ReportItem[];
      pagination: { total: number; page: number; page_size: number; total_pages: number };
    }>(`/cases/${caseId}/reports`);
  },
  create(caseId: string, reportType: string) {
    return apiRequest<ReportItem>(`/cases/${caseId}/reports`, {
      method: "POST",
      body: { report_type: reportType },
    });
  },
  generate(reportId: string) {
    return apiRequest<ReportItem>(`/reports/${reportId}/generate`, { method: "POST" });
  },
  verify(reportId: string) {
    return apiRequest<{ verified: boolean; status: string }>(`/reports/${reportId}/verify`, {
      method: "POST",
    });
  },
  createBundle(caseId: string) {
    return apiRequest<ReportItem & { manifest: { files: Array<{ file_name: string }> } }>(
      `/cases/${caseId}/evidence-bundles`,
      { method: "POST" },
    );
  },
  async download(reportId: string, reportType: string, accessToken: string | null) {
    const url = `${env.apiBaseUrl}/reports/${reportId}/download`;
    const res = await fetch(url, {
      headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
      credentials: "include",
    });
    if (!res.ok) throw new Error(`Download failed (${res.status})`);
    const blob = await res.blob();
    const a = document.createElement("a");
    a.href = URL.createObjectURL(blob);
    a.download = `cybertrace_${reportType}_${reportId.slice(0, 8)}`;
    a.click();
    URL.revokeObjectURL(a.href);
  },
};
