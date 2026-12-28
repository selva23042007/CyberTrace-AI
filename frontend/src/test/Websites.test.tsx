import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { WebsitesPage } from "@/pages/WebsitesPage";

vi.mock("@/features/auth/AuthContext", () => ({
  useAuth: () => ({
    user: {
      id: "00000000-0000-0000-0000-000000000001",
      email: "admin@example.org",
      full_name: "Admin Operator",
      roles: ["admin"],
      permissions: ["system.read"],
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
    JSON.stringify({ success: true, data, meta: { request_id: "req-web-ui" } }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

describe("Task 08 Website Intelligence Workspace", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders Playwright availability honestly and lists both website adapters", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = typeof input === "string" ? input : input.toString();
      if (url.includes("/website-adapters/status")) {
        return jsonResponse({
          playwright: {
            engine: "playwright_chromium",
            installed: false,
            status: "playwright_not_installed",
            install_hint: "pip install playwright && playwright install chromium",
          },
          adapters: [],
        });
      }
      return jsonResponse([
        {
          adapter_id: "ecommerce_a",
          display_name: "ApexDemo Catalogue (Site A)",
          target_domain: "apexdemo-test.example.org",
          layout_description: "Table catalogue layout.",
          available: true,
        },
        {
          adapter_id: "ecommerce_b",
          display_name: "NovaMart Hub (Site B)",
          target_domain: "novamart-test.example.org",
          layout_description: "Dynamic card layout.",
          available: true,
        },
      ]);
    });

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <MemoryRouter>
          <WebsitesPage />
        </MemoryRouter>
      </QueryClientProvider>,
    );

    await waitFor(() => {
      expect(screen.getByText("ApexDemo Catalogue (Site A)")).toBeInTheDocument();
    });
    expect(screen.getByText("NovaMart Hub (Site B)")).toBeInTheDocument();
    expect(screen.getByText("PLAYWRIGHT NOT INSTALLED")).toBeInTheDocument();
  });
});
