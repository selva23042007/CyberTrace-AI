import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { ConnectorsPage } from "@/pages/ConnectorsPage";

vi.mock("@/features/auth/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "00000000-0000-0000-0000-000000000001",
      email: "admin@example.org",
      full_name: "Admin Operator",
      roles: ["admin"],
      permissions: ["system.read", "system.connectors.manage"],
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
    JSON.stringify({ success: true, data, meta: { request_id: "req-conn-ui" } }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

describe("Task 07 Connector Management Workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders connector statuses honestly without exposing secrets", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/ai/provider/status")) {
        return jsonResponse({
          provider: "openrouter",
          model: "nvidia/nemotron-3.5-super-vl:free",
          is_configured: false,
          note: "OPENROUTER_API_KEY not configured.",
        });
      }
      if (url.includes("/connectors/outbound-queue")) {
        return jsonResponse({
          counts: { pending: 1, approved: 1, rejected: 0, sent: 0 },
          items: [
            {
              message_id: "00000000-0000-0000-0000-000000000101",
              case_id: "00000000-0000-0000-0000-000000000201",
              case_reference: "CYB-2026-000101",
              conversation_id: "00000000-0000-0000-0000-000000000301",
              external_conversation_id: "tg-conv-101",
              conversation_status: "open",
              proposed_reply: "Pending synthetic follow-up.",
              incoming_message: "Hello from synthetic test.",
              incoming_sender: "***3127",
              status: "pending",
              review_comment: null,
              reviewed_at: null,
              sent_at: "2026-12-27T10:00:00Z",
            },
            {
              message_id: "00000000-0000-0000-0000-000000000102",
              case_id: "00000000-0000-0000-0000-000000000201",
              case_reference: "CYB-2026-000101",
              conversation_id: "00000000-0000-0000-0000-000000000301",
              external_conversation_id: "tg-conv-102",
              conversation_status: "open",
              proposed_reply: "Approved synthetic reply ready to send.",
              incoming_message: "Second test inquiry.",
              incoming_sender: "***3127",
              status: "approved",
              review_comment: "Looks safe.",
              reviewed_at: "2026-12-27T10:05:00Z",
              sent_at: "2026-12-27T10:01:00Z",
            },
          ],
        });
      }
      if (url.includes("/events")) {
        return jsonResponse({
          items: [],
          pagination: { total: 0, page: 1, page_size: 20, total_pages: 1 },
        });
      }
      return jsonResponse([
        {
          connector_id: "synthetic",
          platform: "synthetic",
          display_name: "Synthetic Test Connector",
          version: "1.0.0",
          state: "configured",
          configured: true,
          sandbox_mode: true,
          is_live_verified: true,
          capabilities: ["inbound_events"],
          detail: "Synthetic sandbox harness ready.",
          setup_requirements: "No external credentials required.",
        },
        {
          connector_id: "telegram",
          platform: "telegram",
          display_name: "Telegram Bot API",
          version: "1.0.0",
          state: "not_configured",
          configured: false,
          sandbox_mode: true,
          is_live_verified: false,
          capabilities: ["webhook_inbound"],
          detail: "TELEGRAM_BOT_TOKEN is not configured.",
          setup_requirements: "Create bot via @BotFather.",
        },
      ]);
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <ConnectorsPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("Synthetic Test Connector")).toBeInTheDocument();
    });
    expect(screen.getByText("OpenRouter AI Provider")).toBeInTheDocument();
    expect(screen.getByText("Telegram Bot API")).toBeInTheDocument();
    expect(screen.getAllByText("NOT CONFIGURED").length).toBeGreaterThanOrEqual(2);

    // Outbound Approval Queue KPIs & separated Approve / Reject / Send controls
    await waitFor(() => {
      expect(screen.getByText("Outbound Approval Queue")).toBeInTheDocument();
      expect(screen.getByText("Pending synthetic follow-up.")).toBeInTheDocument();
    });
    expect(screen.getByText("Pending Approval")).toBeInTheDocument();
    expect(screen.getByText("Approved")).toBeInTheDocument();
    expect(screen.getByText("Rejected")).toBeInTheDocument();
    expect(screen.getByText("Successfully Sent")).toBeInTheDocument();
    expect(screen.getByText("Approved synthetic reply ready to send.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Approve" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reject" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Send via Telegram" })).toBeInTheDocument();
  });
});
