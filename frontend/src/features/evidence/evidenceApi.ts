import { apiRequest, ApiClientError } from "@/lib/api-client";
import { env } from "@/lib/env";
import type { PaginatedData } from "@/types/api";

export interface EvidenceItem {
  id: string;
  case_id: string;
  message_id: string | null;
  evidence_type: string;
  file_name: string;
  mime_type: string;
  file_size: number;
  sha256_hash: string;
  collected_by: string | null;
  collected_at: string;
  integrity_status: "recorded" | "verified" | "mismatch" | "unavailable";
}

export interface EvidenceVerificationItem {
  id: string;
  evidence_id: string;
  verification_method: string;
  expected_hash: string;
  calculated_hash: string;
  verification_result: "match" | "mismatch" | "error";
  verified_by: string | null;
  verified_at: string;
}

export const evidenceApi = {
  listByCase: (caseId: string, page = 1, pageSize = 20) =>
    apiRequest<PaginatedData<EvidenceItem>>(
      `/cases/${caseId}/evidence?page=${page}&page_size=${pageSize}`,
    ),

  upload: async (
    caseId: string,
    file: File,
    evidenceType: string,
    accessToken: string | null,
  ): Promise<EvidenceItem> => {
    const form = new FormData();
    form.append("file", file);
    form.append("evidence_type", evidenceType);

    const headers = new Headers({ Accept: "application/json" });
    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }

    const res = await fetch(`${env.apiBaseUrl}/cases/${caseId}/evidence`, {
      method: "POST",
      credentials: "include",
      headers,
      body: form,
    });
    const payload = await res.json().catch(() => null);
    if (!res.ok || !payload?.success) {
      throw new ApiClientError(
        payload?.error?.message ?? `Upload failed (HTTP ${res.status}).`,
        {
          status: res.status,
          code: payload?.error?.code ?? `HTTP_${res.status}`,
          requestId: payload?.meta?.request_id ?? res.headers.get("X-Request-ID"),
        },
      );
    }
    return payload.data as EvidenceItem;
  },

  verify: (evidenceId: string) =>
    apiRequest<EvidenceVerificationItem>(`/evidence/${evidenceId}/verify`, {
      method: "POST",
    }),

  listVerifications: (evidenceId: string) =>
    apiRequest<EvidenceVerificationItem[]>(`/evidence/${evidenceId}/verifications`),

  download: async (evidenceId: string, filename: string, accessToken: string | null) => {
    const headers = new Headers();
    if (accessToken) {
      headers.set("Authorization", `Bearer ${accessToken}`);
    }
    const res = await fetch(`${env.apiBaseUrl}/evidence/${evidenceId}/download`, {
      method: "GET",
      credentials: "include",
      headers,
    });
    if (!res.ok) {
      throw new ApiClientError(`Download failed (HTTP ${res.status}).`, {
        status: res.status,
        code: `HTTP_${res.status}`,
      });
    }
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },
};
