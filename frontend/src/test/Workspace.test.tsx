import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { CaseDetailPage } from "@/pages/CaseDetailPage";
import { CasesPage } from "@/pages/CasesPage";
import { MfaPage } from "@/pages/MfaPage";

let mockPermissions: string[] = [];

vi.mock("@/features/auth/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "00000000-0000-0000-0000-000000000001",
      email: "investigator@example.org",
      full_name: "Test Investigator",
      roles: ["senior_investigator"],
      permissions: mockPermissions,
    },
    accessToken: "test-access-token",
    isAuthenticated: true,
    isLoading: false,
    sessionExpired: false,
    hasPermission: (perm: string) => mockPermissions.includes(perm),
    login: vi.fn(),
    logout: vi.fn(),
    clearSessionExpired: vi.fn(),
  }),
}));

function jsonResponse(data: unknown, status = 200) {
  return new Response(
    JSON.stringify({ success: true, data, meta: { request_id: "req-ws-test" } }),
    { status, headers: { "Content-Type": "application/json" } },
  );
}

function renderWithQuery(ui: React.ReactElement, initialEntry = "/") {
  const qc = new QueryClient({
    defaultOptions: { queries: { retry: false } },
  });
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialEntry]}>{ui}</MemoryRouter>
    </QueryClientProvider>,
  );
}

describe("Task 04 Investigator Workspace UI", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    mockPermissions = [];
  });

  it("renders case list with live API data and hides create button without permission", async () => {
    mockPermissions = ["cases.read"];
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      jsonResponse({
        items: [
          {
            id: "case-1",
            case_reference: "CYB-2026-000001",
            title: "Synthetic UPI Fraud Lead",
            status: "open",
            priority: "high",
            severity: "medium",
            case_type: "upi_fraud",
            created_at: "2026-05-01T10:00:00Z",
          },
        ],
        pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
      }),
    );

    renderWithQuery(<CasesPage />, "/cases");
    await waitFor(() => {
      expect(screen.getByText("CYB-2026-000001")).toBeInTheDocument();
    });
    expect(screen.getByText("Synthetic UPI Fraud Lead")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /New Case/i })).not.toBeInTheDocument();
  });

  it("renders case details, notes submission, conversation timeline, and evidence vault", async () => {
    mockPermissions = [
      "cases.read",
      "cases.notes.create",
      "conversations.read",
      "conversations.pause",
      "conversations.stop",
      "evidence.read",
      "evidence.create",
      "evidence.verify",
    ];

    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/cases/case-1/notes")) {
        return jsonResponse({
          items: [
            {
              id: "note-1",
              case_id: "case-1",
              note_type: "investigation_update",
              content: "Initial synthetic observation recorded.",
              created_at: "2026-05-01T11:00:00Z",
            },
          ],
          pagination: { page: 1, page_size: 20, total: 1, total_pages: 1 },
        });
      }
      if (url.includes("/cases/case-1/conversations")) {
        return jsonResponse({
          items: [
            {
              id: "conv-1",
              case_id: "case-1",
              connected_account_id: "acct-1",
              external_conversation_id: "sandbox-thread-1",
              conversation_status: "open",
              started_at: "2026-05-01T10:00:00Z",
              created_at: "2026-05-01T10:00:00Z",
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
        });
      }
      if (url.includes("/conversations/conv-1/messages")) {
        return jsonResponse({
          items: [
            {
              id: "msg-1",
              conversation_id: "conv-1",
              external_message_id: "ext-msg-1",
              sender_type: "external_participant",
              message_content: "Synthetic incoming message.",
              message_type: "text",
              sent_at: "2026-05-01T10:05:00Z",
              received_at: "2026-05-01T10:05:01Z",
              source_metadata: {},
            },
          ],
          total: 1,
          page: 1,
          page_size: 50,
        });
      }
      if (url.includes("/cases/case-1/evidence")) {
        return jsonResponse({
          items: [
            {
              id: "ev-1",
              case_id: "case-1",
              evidence_type: "transcript",
              file_name: "sample_log.txt",
              mime_type: "text/plain",
              file_size: 42,
              sha256_hash: "a".repeat(64),
              collected_at: "2026-05-01T10:10:00Z",
              integrity_status: "verified",
            },
          ],
          total: 1,
          page: 1,
          page_size: 20,
        });
      }
      return jsonResponse({
        id: "case-1",
        case_reference: "CYB-2026-000001",
        title: "Synthetic Case Detail",
        description: "Case overview description.",
        status: "open",
        priority: "high",
        severity: "medium",
        version: 1,
        tags: [],
      });
    });

    renderWithQuery(
      <Routes>
        <Route path="/cases/:caseId" element={<CaseDetailPage />} />
      </Routes>,
      "/cases/case-1",
    );

    await waitFor(() => {
      expect(screen.getByText("Synthetic Case Detail")).toBeInTheDocument();
    });

    // Switch to Notes tab.
    fireEvent.click(screen.getByRole("button", { name: "notes" }));
    await waitFor(() => {
      expect(screen.getByText("Initial synthetic observation recorded.")).toBeInTheDocument();
    });
    expect(screen.getByRole("button", { name: /Add Note/i })).toBeInTheDocument();

    // Switch to Conversations tab and open message timeline.
    fireEvent.click(screen.getByRole("button", { name: "conversations" }));
    await waitFor(() => {
      expect(screen.getByText("sandbox-thread-1")).toBeInTheDocument();
    });
    fireEvent.click(screen.getByText("sandbox-thread-1"));
    await waitFor(() => {
      expect(screen.getByText("Synthetic incoming message.")).toBeInTheDocument();
    });

    // Switch to Evidence tab.
    fireEvent.click(screen.getByRole("button", { name: "evidence" }));
    await waitFor(() => {
      expect(screen.getByText("sample_log.txt")).toBeInTheDocument();
    });
    expect(screen.getByText(/Upload Evidence/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Verify/i })).toBeInTheDocument();
  });

  it("renders MFA enrollment flow and clears secret after verification", async () => {
    let enabled = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.endsWith("/auth/mfa/enroll")) {
        return jsonResponse({
          secret: "JBSWY3DPEHPK3PXP",
          otpauth_uri: "otpauth://totp/CyberTrace:test?secret=JBSWY3DPEHPK3PXP",
          recovery_codes: ["CODE-1111", "CODE-2222"],
        });
      }
      if (url.endsWith("/auth/mfa/verify")) {
        enabled = true;
        return jsonResponse({ is_enabled: true });
      }
      return jsonResponse({ is_enabled: enabled, remaining_recovery_codes: enabled ? 2 : 0 });
    });

    renderWithQuery(<MfaPage />, "/mfa");
    await waitFor(() => {
      expect(screen.getByText("NOT ENABLED")).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Enable TOTP MFA/i }));
    await waitFor(() => {
      expect(screen.getByText("JBSWY3DPEHPK3PXP")).toBeInTheDocument();
    });
    expect(screen.getByText("CODE-1111")).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/6-digit TOTP verification code/i), {
      target: { value: "123456" },
    });
    fireEvent.click(screen.getByRole("button", { name: /Verify & Activate/i }));

    await waitFor(() => {
      expect(screen.queryByText("JBSWY3DPEHPK3PXP")).not.toBeInTheDocument();
    });
    expect(screen.getByText("ENABLED")).toBeInTheDocument();
  });
});
