import { apiRequest } from "@/lib/api-client";

export interface ConnectorStatusInfo {
  connector_id: string;
  platform: string;
  display_name: string;
  version: string;
  state: string;
  configured: boolean;
  sandbox_mode: boolean;
  is_live_verified: boolean;
  capabilities: string[];
  last_sync_at?: string | null;
  last_error_at?: string | null;
  last_error_detail?: string | null;
  detail: string;
  setup_requirements: string;
}

export interface ConnectorEventItem {
  id: string;
  event_type: string;
  external_event_id: string;
  processing_status: string;
  received_at: string;
  processed_at?: string | null;
}

export interface OutboundQueueItem {
  message_id: string;
  case_id: string;
  case_reference: string;
  conversation_id: string;
  external_conversation_id: string;
  conversation_status: string;
  proposed_reply: string;
  incoming_message: string | null;
  incoming_sender: string | null;
  status: "pending" | "approved" | "rejected" | "sent";
  review_comment: string | null;
  reviewed_at: string | null;
  sent_at: string;
}

export interface OutboundQueueResponse {
  counts: {
    pending: number;
    approved: number;
    rejected: number;
    sent: number;
  };
  items: OutboundQueueItem[];
}

export const connectorsApi = {
  list() {
    return apiRequest<ConnectorStatusInfo[]>("/connectors");
  },
  validate(connectorId: string) {
    return apiRequest<{ connector_id: string; valid: boolean; detail: string }>(
      `/connectors/${connectorId}/validate`,
      { method: "POST" },
    );
  },
  connect(connectorId: string) {
    return apiRequest<ConnectorStatusInfo>(`/connectors/${connectorId}/connect`, {
      method: "POST",
    });
  },
  disconnect(connectorId: string) {
    return apiRequest<ConnectorStatusInfo>(`/connectors/${connectorId}/disconnect`, {
      method: "POST",
    });
  },
  listEvents(connectorId: string) {
    return apiRequest<{
      items: ConnectorEventItem[];
      pagination: { total: number; page: number; page_size: number; total_pages: number };
    }>(`/connectors/${connectorId}/events`);
  },
  getOutboundQueue() {
    return apiRequest<OutboundQueueResponse>("/connectors/outbound-queue");
  },
  approveMessage(messageId: string, comment: string) {
    return apiRequest<{ approval_id: string; status: string }>(
      `/connectors/messages/${messageId}/approve`,
      { method: "POST", body: { comment } },
    );
  },
  rejectMessage(messageId: string, comment: string) {
    return apiRequest<{ approval_id: string; status: string }>(
      `/connectors/messages/${messageId}/reject`,
      { method: "POST", body: { comment } },
    );
  },
  sendMessage(messageId: string, connectorId: string, recipient: string) {
    return apiRequest<{
      message_id: string;
      state: string;
      external_message_id: string | null;
      simulated: boolean;
      detail: string;
    }>(`/connectors/messages/${messageId}/send`, {
      method: "POST",
      body: { connector_id: connectorId, recipient },
    });
  },
};
