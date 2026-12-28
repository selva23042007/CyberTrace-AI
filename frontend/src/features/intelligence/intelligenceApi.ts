import { apiRequest } from "@/lib/api-client";

export interface GraphNode {
  id: string;
  node_type:
    | "case"
    | "connected_account"
    | "conversation"
    | "message"
    | "indicator"
    | "profile"
    | "evidence";
  label: string;
  source_table: string;
  source_id: string;
  metadata: Record<string, unknown>;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  edge_type: string;
  label: string;
  match_type?: string | null;
  review_status?: string | null;
  confidence_score?: number | null;
  source_table: string;
  source_id: string;
  metadata: Record<string, unknown>;
}

export interface GraphSummary {
  total_nodes: number;
  total_edges: number;
  indicators_count: number;
  conversations_count: number;
  exact_matches: number;
  similarity_candidates: number;
  contradictions_count: number;
  pending_reviews: number;
  truncated: boolean;
}

export interface GraphResponse {
  case_id: string;
  summary: GraphSummary;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface FraudPatternCandidate {
  pattern_id: string;
  case_id: string;
  category: string;
  title: string;
  observed_indicators: string[];
  relevant_message_ids: string[];
  supporting_evidence_ids: string[];
  contradicting_evidence: string[];
  matched_signals: string[];
  directly_observed: string[];
  unverified_claims: string[];
  ai_interpretation: string;
  confidence_assessment: number;
  unresolved_questions: string[];
  review_status: string;
  review_required: boolean;
}

export interface RelationshipDetail {
  id: string;
  case_id: string;
  source_display_value: string;
  target_display_value: string;
  source_indicator_type: string;
  target_indicator_type: string;
  relationship_type: string;
  match_type: string;
  confidence_score: number;
  explanation: string;
  review_status: string;
  contradicting_evidence: string[];
  supporting_sources: Array<{
    id: string;
    message_id: string;
    conversation_id: string;
    source_excerpt: string;
    extraction_method: string;
    message_sent_at: string;
    sender_type: string;
  }>;
}

export const intelligenceApi = {
  getGraph(
    caseId: string,
    filters?: { indicator_type?: string; review_status?: string },
  ) {
    const qs = new URLSearchParams();
    if (filters?.indicator_type) qs.set("indicator_type", filters.indicator_type);
    if (filters?.review_status) qs.set("review_status", filters.review_status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return apiRequest<GraphResponse>(`/intelligence/cases/${caseId}/graph${suffix}`);
  },
  getPatterns(caseId: string) {
    return apiRequest<FraudPatternCandidate[]>(`/intelligence/cases/${caseId}/patterns`);
  },
  getRelationship(relationshipId: string) {
    return apiRequest<RelationshipDetail>(`/intelligence/relationships/${relationshipId}`);
  },
  correlate(caseId: string) {
    return apiRequest<{ relationships_persisted: number }>(
      `/intelligence/cases/${caseId}/correlate`,
      { method: "POST" },
    );
  },
  reviewRelationship(
    relationshipId: string,
    decision: "approved" | "rejected" | "requires_revision",
    comment: string,
  ) {
    return apiRequest(`/intelligence/relationships/${relationshipId}/review`, {
      method: "POST",
      body: { decision, comment },
    });
  },
  reviewPattern(
    caseId: string,
    patternId: string,
    decision: "approved" | "rejected" | "requires_revision",
    comment: string,
  ) {
    return apiRequest(`/intelligence/patterns/${patternId}/review`, {
      method: "POST",
      body: { case_id: caseId, decision, comment },
    });
  },
};
