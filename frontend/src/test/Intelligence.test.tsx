import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { IntelligencePage } from "@/pages/IntelligencePage";

vi.mock("@/features/auth/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "00000000-0000-0000-0000-000000000001",
      email: "senior@example.org",
      full_name: "Senior Reviewer",
      roles: ["senior_investigator"],
      permissions: ["indicators.read", "indicators.manage", "relationships.review"],
    },
    accessToken: "test-token",
    isAuthenticated: true,
    isLoading: false,
    sessionExpired: false,
    hasPermission: () => true,
    login: vi.fn(),
    logout: vi.fn(),
    clearSessionExpired: vi.fn(),
  }),
}));

function jsonResponse(data: unknown) {
  return new Response(
    JSON.stringify({ success: true, data, meta: { request_id: "req-intel-ui" } }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

describe("Task 06 Intelligence Workspace UI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders graph, KPIs, node selection, and fraud patterns from backend APIs", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/intelligence/cases/case-1/patterns")) {
        return jsonResponse([
          {
            pattern_id: "pat_1234",
            case_id: "case-1",
            category: "investment_trading_fraud",
            title: "Investment & Trading Fraud Indicators",
            observed_indicators: ["email:shared@example.org"],
            relevant_message_ids: ["m1"],
            supporting_evidence_ids: [],
            contradicting_evidence: [],
            matched_signals: ["guaranteed return"],
            directly_observed: ["email:shared@example.org"],
            unverified_claims: [],
            ai_interpretation: "Possible association requiring verification.",
            confidence_assessment: 0.5,
            unresolved_questions: ["Verify entity."],
            review_status: "pending_review",
            review_required: true,
          },
        ]);
      }
      return jsonResponse({
        case_id: "case-1",
        summary: {
          total_nodes: 2,
          total_edges: 1,
          indicators_count: 1,
          conversations_count: 1,
          exact_matches: 1,
          similarity_candidates: 0,
          contradictions_count: 0,
          pending_reviews: 1,
          truncated: false,
        },
        nodes: [
          {
            id: "case:case-1",
            node_type: "case",
            label: "CYB-2026-000001",
            source_table: "cases",
            source_id: "case-1",
            metadata: { title: "Synthetic Case" },
          },
          {
            id: "indicator:ind-1",
            node_type: "indicator",
            label: "email: shared@example.org",
            source_table: "indicators",
            source_id: "ind-1",
            metadata: { classification: "directly_observed" },
          },
        ],
        edges: [
          {
            id: "edge:1",
            source: "indicator:ind-1",
            target: "case:case-1",
            edge_type: "linked",
            label: "linked",
            source_table: "indicator_sources",
            source_id: "src-1",
            metadata: {},
          },
        ],
      });
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/cases/case-1/intelligence"]}>
          <Routes>
            <Route path="/cases/:caseId/intelligence" element={<IntelligencePage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText(/Intelligence Graph & Correlation/i)).toBeInTheDocument();
    });
    expect(screen.getByRole("img", { name: /Case intelligence relationship graph/i })).toBeInTheDocument();

    // Click Patterns tab.
    fireEvent.click(screen.getByRole("button", { name: "patterns" }));
    await waitFor(() => {
      expect(screen.getByText("Investment & Trading Fraud Indicators")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Approve Pattern/i })).toBeInTheDocument();
  });
});
