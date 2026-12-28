import { apiRequest } from "@/lib/api-client";
import type { PaginatedData } from "@/types/api";
import type {
  CaseActivityItem,
  CaseAssignmentHistoryItem,
  CaseCreatePayload,
  CaseDetail,
  CaseListFilters,
  CaseMember,
  CaseMemberRole,
  CaseNote,
  CaseNoteType,
  CaseStatus,
  CaseStatusHistoryItem,
  CaseSummary,
  CaseTag,
  CaseUpdatePayload,
} from "@/types/cases";

function buildQuery(filters: CaseListFilters = {}): string {
  const params = new URLSearchParams();
  Object.entries(filters).forEach(([key, value]) => {
    if (value !== undefined && value !== null && value !== "") {
      params.set(key, String(value));
    }
  });
  const qs = params.toString();
  return qs ? `?${qs}` : "";
}

export const casesApi = {
  create: (payload: CaseCreatePayload) =>
    apiRequest<CaseDetail>("/cases/", { method: "POST", body: payload }),

  list: (filters?: CaseListFilters) =>
    apiRequest<PaginatedData<CaseSummary>>(`/cases/${buildQuery(filters)}`),

  getById: (caseId: string) => apiRequest<CaseDetail>(`/cases/${caseId}`),

  update: (caseId: string, payload: CaseUpdatePayload) =>
    apiRequest<CaseDetail>(`/cases/${caseId}`, { method: "PATCH", body: payload }),

  assign: (caseId: string, assigneeId: string, reason = "") =>
    apiRequest<CaseDetail>(`/cases/${caseId}/assign`, {
      method: "PUT",
      body: { assignee_id: assigneeId, reason },
    }),

  listMembers: (caseId: string) => apiRequest<CaseMember[]>(`/cases/${caseId}/members`),

  addMember: (caseId: string, userId: string, memberRole: CaseMemberRole) =>
    apiRequest<CaseMember>(`/cases/${caseId}/members`, {
      method: "POST",
      body: { user_id: userId, member_role: memberRole },
    }),

  removeMember: (caseId: string, userId: string) =>
    apiRequest<{ status: string; user_id: string }>(`/cases/${caseId}/members/${userId}`, {
      method: "DELETE",
    }),

  changeStatus: (caseId: string, newStatus: CaseStatus, reason = "", version?: number) =>
    apiRequest<CaseDetail>(`/cases/${caseId}/status`, {
      method: "POST",
      body: { new_status: newStatus, reason, version },
    }),

  close: (caseId: string, reason: string, version?: number) =>
    apiRequest<CaseDetail>(`/cases/${caseId}/close`, {
      method: "POST",
      body: { reason, version },
    }),

  reopen: (caseId: string, reason: string, version?: number) =>
    apiRequest<CaseDetail>(`/cases/${caseId}/reopen`, {
      method: "POST",
      body: { reason, version },
    }),

  archive: (caseId: string, reason = "Archived", version?: number) =>
    apiRequest<CaseDetail>(`/cases/${caseId}/archive`, {
      method: "POST",
      body: { reason, version },
    }),

  listNotes: (caseId: string, page = 1, pageSize = 20) =>
    apiRequest<PaginatedData<CaseNote>>(
      `/cases/${caseId}/notes?page=${page}&page_size=${pageSize}`,
    ),

  addNote: (caseId: string, content: string, noteType: CaseNoteType = "general") =>
    apiRequest<CaseNote>(`/cases/${caseId}/notes`, {
      method: "POST",
      body: { content, note_type: noteType, is_internal: true },
    }),

  editNote: (caseId: string, noteId: string, content: string, noteType?: CaseNoteType) =>
    apiRequest<CaseNote>(`/cases/${caseId}/notes/${noteId}`, {
      method: "PATCH",
      body: { content, note_type: noteType },
    }),

  listTags: (caseId: string) => apiRequest<CaseTag[]>(`/cases/${caseId}/tags`),

  addTag: (caseId: string, name: string, description = "") =>
    apiRequest<CaseTag>(`/cases/${caseId}/tags`, {
      method: "POST",
      body: { name, description },
    }),

  removeTag: (caseId: string, tagId: string) =>
    apiRequest<{ status: string; tag_id: string }>(`/cases/${caseId}/tags/${tagId}`, {
      method: "DELETE",
    }),

  getActivity: (caseId: string, page = 1, pageSize = 30) =>
    apiRequest<PaginatedData<CaseActivityItem>>(
      `/cases/${caseId}/activity?page=${page}&page_size=${pageSize}`,
    ),

  getStatusHistory: (caseId: string) =>
    apiRequest<CaseStatusHistoryItem[]>(`/cases/${caseId}/status-history`),

  getAssignmentHistory: (caseId: string) =>
    apiRequest<CaseAssignmentHistoryItem[]>(`/cases/${caseId}/assignment-history`),
};
