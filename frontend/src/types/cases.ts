export type CasePriority = "low" | "medium" | "high" | "critical";
export type CaseSeverity = "informational" | "low" | "medium" | "high" | "critical";
export type CaseStatus =
  | "draft"
  | "open"
  | "under_investigation"
  | "pending_review"
  | "on_hold"
  | "closed"
  | "archived";

export type CaseMemberRole =
  | "case_owner"
  | "lead_investigator"
  | "investigator"
  | "reviewer"
  | "observer";

export type CaseNoteType =
  | "general"
  | "investigation_update"
  | "observation"
  | "hypothesis"
  | "review_comment"
  | "decision";

export interface UserBrief {
  id: string;
  email: string;
  full_name: string;
}

export interface CaseTag {
  id: string;
  name: string;
  description: string;
  created_at: string;
}

export interface CaseMember {
  id: string;
  case_id: string;
  user_id: string;
  member_role: CaseMemberRole;
  access_level: string;
  is_active: boolean;
  added_by: string | null;
  added_at: string;
  removed_at: string | null;
  user: UserBrief | null;
}

export interface CaseSummary {
  id: string;
  case_reference: string;
  title: string;
  case_type: string;
  priority: CasePriority;
  severity: CaseSeverity;
  status: CaseStatus;
  created_by: string;
  assigned_to: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  tags: CaseTag[];
}

export interface CaseDetail extends CaseSummary {
  description: string;
  opened_at: string | null;
  closed_at: string | null;
  archived_at: string | null;
  closure_reason: string | null;
  creator: UserBrief | null;
  assignee: UserBrief | null;
  active_members: CaseMember[];
  available_actions: string[];
}

export interface CaseNote {
  id: string;
  case_id: string;
  author_id: string;
  note_type: CaseNoteType;
  content: string;
  is_internal: boolean;
  edited_by: string | null;
  is_deleted: boolean;
  created_at: string;
  updated_at: string;
}

export interface CaseStatusHistoryItem {
  id: string;
  case_id: string;
  previous_status: string | null;
  new_status: string;
  changed_by: string | null;
  reason: string;
  changed_at: string;
}

export interface CaseAssignmentHistoryItem {
  id: string;
  case_id: string;
  previous_assignee_id: string | null;
  new_assignee_id: string | null;
  assigned_by: string | null;
  reason: string;
  assigned_at: string;
}

export interface CaseActivityItem {
  id: string;
  case_id: string;
  actor_id: string | null;
  activity_type: string;
  description: string;
  metadata: Record<string, unknown>;
  created_at: string;
}

export interface CaseListFilters {
  status?: CaseStatus;
  priority?: CasePriority;
  severity?: CaseSeverity;
  case_type?: string;
  assigned_to?: string;
  created_by?: string;
  tag?: string;
  created_after?: string;
  created_before?: string;
  search?: string;
  sort_by?: string;
  sort_order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface CaseCreatePayload {
  title: string;
  description?: string;
  case_type: string;
  priority?: CasePriority;
  severity?: CaseSeverity;
  assigned_to?: string | null;
}

export interface CaseUpdatePayload {
  version: number;
  title?: string;
  description?: string;
  case_type?: string;
  priority?: CasePriority;
  severity?: CaseSeverity;
}
