import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { AppRoutes, createQueryClient } from "@/app/App";
import { AuthProvider } from "@/features/auth/AuthContext";

function renderAt(route: string) {
  const queryClient = createQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <MemoryRouter initialEntries={[route]}>
          <AppRoutes />
        </MemoryRouter>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe("CyberTrace AI Frontend Foundation", () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("renders live backend readiness checks on the overview page", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValueOnce(
      new Response(
        JSON.stringify({
          success: true,
          data: {
            status: "ready",
            service: "CyberTrace AI",
            version: "0.1.0",
            environment: "testing",
            checks: {
              database: { status: "ok", detail: "PostgreSQL connectivity verified." },
              llm_provider: { status: "unconfigured", detail: "Not configured." },
            },
          },
          meta: { request_id: "req-ui-test" },
        }),
        { status: 200, headers: { "Content-Type": "application/json" } },
      ),
    );

    renderAt("/");
    expect(screen.getByText(/CyberTrace AI Platform Control Plane/i)).toBeInTheDocument();

    await waitFor(() => {
      expect(screen.getByText("PostgreSQL connectivity verified.")).toBeInTheDocument();
    });
    expect(screen.getByText("UNCONFIGURED")).toBeInTheDocument();
  });

  it("redirects unauthenticated visitors away from protected routes", () => {
    renderAt("/dashboard");
    expect(screen.getByText("Operator Sign In")).toBeInTheDocument();
  });
});
