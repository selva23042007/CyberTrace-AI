import { useState, type FormEvent } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { LockKeyhole } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { ApiClientError } from "@/lib/api-client";

export function LoginPage() {
  const { login, isLoading, sessionExpired, clearSessionExpired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const redirectTo = (location.state as { from?: string } | null)?.from || "/dashboard";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<{ message: string; requestId?: string | null } | null>(
    null,
  );

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setError(null);
    clearSessionExpired();
    try {
      await login(email.trim(), password);
      navigate(redirectTo, { replace: true });
    } catch (err) {
      if (err instanceof ApiClientError) {
        setError({ message: err.message, requestId: err.requestId });
      } else {
        setError({ message: "Sign-in failed. Verify backend connectivity and try again." });
      }
    }
  };

  return (
    <div className="mx-auto max-w-md py-8">
      <SurfaceCard
        title="Operator Sign In"
        subtitle="Authenticate with your provisioned CyberTrace AI credentials."
      >
        <form onSubmit={handleSubmit} className="space-y-4" noValidate>
          {sessionExpired && !error && (
            <ErrorBanner
              title="Session expired"
              message="Your authentication session expired or was revoked. Please sign in again."
            />
          )}
          {error && (
            <ErrorBanner
              title="Authentication failed"
              message={error.message}
              requestId={error.requestId}
            />
          )}

          <div>
            <label htmlFor="email" className="mb-1.5 block text-xs font-medium text-slate-300">
              Email address
            </label>
            <input
              id="email"
              name="email"
              type="email"
              autoComplete="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="operator@example.org"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 transition focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
            />
          </div>

          <div>
            <label
              htmlFor="password"
              className="mb-1.5 block text-xs font-medium text-slate-300"
            >
              Password
            </label>
            <input
              id="password"
              name="password"
              type="password"
              autoComplete="current-password"
              required
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-slate-100 placeholder-slate-500 transition focus:border-cyan-500 focus:outline-none focus:ring-1 focus:ring-cyan-500"
            />
          </div>

          <button
            type="submit"
            disabled={isLoading || !email.trim() || !password}
            className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <LockKeyhole className="h-4 w-4" aria-hidden="true" />
            {isLoading ? "Authenticating..." : "Sign in"}
          </button>

          <p className="text-[11px] leading-relaxed text-slate-500">
            Access tokens are stored exclusively in memory. No default credentials are shipped;
            provision accounts via <code className="font-mono text-slate-400">seed_dev.py</code>{" "}
            or the admin API.
          </p>
        </form>
      </SurfaceCard>
    </div>
  );
}
