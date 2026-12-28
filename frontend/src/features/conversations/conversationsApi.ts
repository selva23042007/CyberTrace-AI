import { apiRequest } from "@/lib/api-client";
import type { PaginatedData } from "@/types/api";

export interface ConversationItem {
  id: string;
  case_id: string;
  connected_account_id: string;
  external_conversation_id: string;
  conversation_status: "open" | "paused" | "awaiting_review" | "closed" | "archived";
  started_at: string;
  last_message_at: string | null;
  created_at: string;
}

export interface MessageItem {
  id: string;
  conversation_id: string;
  external_message_id: string;
  sender_type: string;
  sender_external_id: string | null;
  message_content: string;
  message_type: string;
  sent_at: string;
  received_at: string;
  source_metadata: Record<string, unknown>;
}

export const conversationsApi = {
  listByCase: (caseId: string, page = 1, pageSize = 20) =>
    apiRequest<PaginatedData<ConversationItem>>(
      `/cases/${caseId}/conversations?page=${page}&page_size=${pageSize}`,
    ),

  listMessages: (conversationId: string, page = 1, pageSize = 50) =>
    apiRequest<PaginatedData<MessageItem>>(
      `/conversations/${conversationId}/messages?page=${page}&page_size=${pageSize}`,
    ),

  pause: (conversationId: string, reason = "Paused by investigator") =>
    apiRequest<ConversationItem>(`/conversations/${conversationId}/pause`, {
      method: "POST",
      body: { reason },
    }),

  resume: (conversationId: string, reason = "Resumed by authorized operator") =>
    apiRequest<ConversationItem>(`/conversations/${conversationId}/resume`, {
      method: "POST",
      body: { reason },
    }),

  stop: (conversationId: string, reason = "Stopped by investigator") =>
    apiRequest<ConversationItem>(`/conversations/${conversationId}/stop`, {
      method: "POST",
      body: { reason },
    }),
};
