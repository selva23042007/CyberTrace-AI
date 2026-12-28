import { NavLink, Outlet, useNavigate } from "react-router-dom";
import {
  Activity,
  Boxes,
  FileSearch,
  FolderKanban,
  Globe,
  KeyRound,
  LayoutDashboard,
  Lock,
  LogIn,
  LogOut,
  Plug,
  ShieldCheck,
} from "lucide-react";
import { useAuth } from "@/features/auth/AuthContext";
import { env } from "@/lib/env";

const navItems = [
  { to: "/", label: "Overview", icon: Activity, requireAuth: false },
  { to: "/dashboard", label: "Dashboard", icon: LayoutDashboard, requireAuth: true },
  {
    to: "/cases",
    label: "Cases",
    icon: FolderKanban,
    requireAuth: true,
    requiredPermission: "cases.view",
  },
  {
    to: "/connectors",
    label: "Connectors",
    icon: Plug,
    requireAuth: true,
    requiredPermission: "system.read",
  },
  {
    to: "/websites",
    label: "Websites",
    icon: Globe,
    requireAuth: true,
    requiredPermission: "system.read",
  },
  { to: "/modules", label: "Modules", icon: Boxes, requireAuth: true },
  { to: "/sessions", label: "Sessions", icon: KeyRound, requireAuth: true },
  { to: "/mfa", label: "MFA", icon: Lock, requireAuth: true },
  {
    to: "/audit",
    label: "Audit Trail",
    icon: FileSearch,
    requireAuth: true,
    requiredPermission: "system.audit.read",
  },
];

export function AppShell() {
  const { user, isAuthenticated, hasPermission, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = async () => {
    await logout();
    navigate("/login", { replace: true });
  };

  return (
    <div className="min-h-screen bg-slate-950 text-slate-100">
      <header className="sticky top-0 z-20 border-b border-slate-800/80 bg-slate-950/90 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg border border-cyan-500/30 bg-cyan-500/10 text-cyan-300">
              <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <p className="text-sm font-semibold tracking-tight text-slate-50">
                {env.appName}
              </p>
              <p className="font-mono text-[11px] uppercase tracking-wider text-slate-400">
                Authorized Investigation Foundation
              </p>
            </div>
          </div>

          <nav className="hidden items-center gap-1 md:flex" aria-label="Primary navigation">
            {navItems
              .filter(
                (item) =>
                  (!item.requireAuth || isAuthenticated) &&
                  (!item.requiredPermission || hasPermission(item.requiredPermission)),
              )
              .map((item) => {
                const Icon = item.icon;
                return (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === "/"}
                    className={({ isActive }) =>
                      `inline-flex items-center gap-2 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                        isActive
                          ? "bg-cyan-500/15 text-cyan-200 ring-1 ring-inset ring-cyan-500/30"
                          : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                      }`
                    }
                  >
                    <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    {item.label}
                  </NavLink>
                );
              })}
          </nav>

          <div className="flex items-center gap-3">
            {isAuthenticated && user ? (
              <>
                <div className="hidden text-right sm:block">
                  <p className="text-xs font-medium text-slate-100">{user.full_name}</p>
                  <p className="font-mono text-[11px] text-slate-400">
                    {user.roles.join(", ") || "no roles"}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleLogout}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 transition hover:border-slate-600 hover:bg-slate-800"
                >
                  <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                  Sign out
                </button>
              </>
            ) : (
              <NavLink
                to="/login"
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
              >
                <LogIn className="h-3.5 w-3.5" aria-hidden="true" />
                Sign in
              </NavLink>
            )}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-8 sm:px-6">
        <Outlet />
      </main>

      <footer className="border-t border-slate-800/70 py-5">
        <div className="mx-auto flex max-w-7xl flex-col items-start justify-between gap-2 px-4 text-xs text-slate-500 sm:flex-row sm:items-center sm:px-6">
          <p>
            Authorized, controlled synthetic environments only. External content is treated as
            untrusted data.
          </p>
          <p className="font-mono uppercase tracking-wider">ENV: {env.appEnv}</p>
        </div>
      </footer>
    </div>
  );
}
