export interface ResponseMeta {
  request_id: string | null;
}

export interface ApiResponse<T> {
  success: true;
  data: T;
  message?: string | null;
  meta: ResponseMeta;
}

export interface ApiErrorBody {
  success: false;
  error: {
    code: string;
    message: string;
    details?: unknown;
  };
  meta: ResponseMeta;
}

export interface PaginationMeta {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface PaginatedData<T> {
  items: T[];
  pagination: PaginationMeta;
}

export interface DependencyCheck {
  status: "ok" | "unconfigured" | "degraded" | "error";
  detail: string;
}

export interface ReadinessStatus {
  status: "ready" | "degraded";
  service: string;
  version: string;
  environment: string;
  checks: Record<string, DependencyCheck>;
}

export interface ModuleItem {
  id: string;
  number: number;
  name: string;
  status: "foundation" | "interface_only" | "planned";
  summary: string;
  target_phase: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  session_id: string;
  csrf_token?: string | null;
}

export interface SessionSummary {
  id: string;
  created_at: string;
  last_activity_at: string;
  expires_at: string;
  ip_address: string | null;
  user_agent: string | null;
  is_current: boolean;
}

export interface AuthenticatedUser {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_verified: boolean;
  roles: string[];
  permissions: string[];
  session_id?: string | null;
  last_login_at: string | null;
  created_at: string;
}

export interface AuditLogItem {
  id: string;
  actor_user_id: string | null;
  actor_email: string | null;
  action: string;
  outcome: string;
  resource_type: string | null;
  resource_id: string | null;
  request_id: string | null;
  ip_address: string | null;
  description: string | null;
  metadata_json: Record<string, unknown>;
  created_at: string;
}
