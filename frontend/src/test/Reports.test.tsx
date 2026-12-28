import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ReportsPage } from "@/pages/ReportsPage";

vi.mock("@/features/auth/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "00000000-0000-0000-0000-000000000001",
      email: "senior@example.org",
      full_name: "Senior Reviewer",
      roles: ["senior_investigator"],
      permissions: ["reports.read", "reports.generate", "evidence.export"],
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

describe("Task 09 Reports & Evidence Bundles UI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders report history and export controls from live APIs", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          success: true,
          data: {
            items: [
              {
                id: "rep-1",
                case_id: "case-1",
                report_type: "pdf",
                report_status: "ready",
                sha256_hash: "b".repeat(64),
                generated_by: "user-1",
                generated_at: "2026-08-01T12:00:00Z",
              },
            ],
            pagination: { total: 1, page: 1, page_size: 20, total_pages: 1 },
          },
          meta: { request_id: "req-rep-ui" },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter initialEntries={["/cases/case-1/reports"]}>
          <Routes>
            <Route path="/cases/:caseId/reports" element={<ReportsPage />} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("READY")).toBeInTheDocument();
    });
    expect(screen.getByText("Reports & Evidence Bundles")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Generate Report/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Build ZIP Evidence Bundle/i })).toBeInTheDocument();
  });
});
