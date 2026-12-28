import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/layout/AppShell";
import { AuthProvider } from "@/features/auth/AuthContext";
import { ProtectedRoute } from "@/features/auth/ProtectedRoute";
import { AuditPage } from "@/pages/AuditPage";
import { CaseDetailPage } from "@/pages/CaseDetailPage";
import { CasesPage } from "@/pages/CasesPage";
import { ConnectorsPage } from "@/pages/ConnectorsPage";
import { DashboardPage } from "@/pages/DashboardPage";
import { IntelligencePage } from "@/pages/IntelligencePage";
import { LoginPage } from "@/pages/LoginPage";
import { MfaPage } from "@/pages/MfaPage";
import { ModulesPage } from "@/pages/ModulesPage";
import { NotFoundPage } from "@/pages/NotFoundPage";
import { OverviewPage } from "@/pages/OverviewPage";
import { ReportsPage } from "@/pages/ReportsPage";
import { SessionsPage } from "@/pages/SessionsPage";
import { UnauthorizedPage } from "@/pages/UnauthorizedPage";
import { WebsitesPage } from "@/pages/WebsitesPage";

export function createQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: {
        staleTime: 15_000,
        refetchOnWindowFocus: false,
      },
    },
  });
}

const defaultQueryClient = createQueryClient();

export function AppRoutes() {
  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route index element={<OverviewPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route
          path="/dashboard"
          element={
            <ProtectedRoute>
              <DashboardPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/connectors"
          element={
            <ProtectedRoute requiredPermission="system.read">
              <ConnectorsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/websites"
          element={
            <ProtectedRoute requiredPermission="system.read">
              <WebsitesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/modules"
          element={
            <ProtectedRoute>
              <ModulesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/cases"
          element={
            <ProtectedRoute requiredPermission="cases.view">
              <CasesPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/cases/:caseId"
          element={
            <ProtectedRoute requiredPermission="cases.view">
              <CaseDetailPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/cases/:caseId/intelligence"
          element={
            <ProtectedRoute requiredPermission="indicators.read">
              <IntelligencePage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/cases/:caseId/reports"
          element={
            <ProtectedRoute requiredPermission="reports.read">
              <ReportsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/mfa"
          element={
            <ProtectedRoute>
              <MfaPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/sessions"
          element={
            <ProtectedRoute>
              <SessionsPage />
            </ProtectedRoute>
          }
        />
        <Route
          path="/audit"
          element={
            <ProtectedRoute requiredPermission="system.audit.read">
              <AuditPage />
            </ProtectedRoute>
          }
        />
        <Route path="/unauthorized" element={<UnauthorizedPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}

export function App() {
  return (
    <QueryClientProvider client={defaultQueryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}
