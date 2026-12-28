import { Link, useLocation } from "react-router-dom";
import { ShieldOff } from "lucide-react";
import { SurfaceCard } from "@/components/ui/SurfaceCard";

export function UnauthorizedPage() {
  const location = useLocation();
  const requiredPermission = (location.state as { requiredPermission?: string } | null)
    ?.requiredPermission;

  return (
    <div className="mx-auto max-w-md py-12 text-center">
      <SurfaceCard>
        <div className="mx-auto flex h-10 w-10 items-center justify-center rounded-full border border-rose-500/30 bg-rose-500/10 text-rose-300">
          <ShieldOff className="h-5 w-5" aria-hidden="true" />
        </div>
        <p className="mt-3 font-mono text-xs uppercase tracking-widest text-rose-400">
          HTTP 403
        </p>
        <h1 className="mt-1 text-xl font-semibold text-white">Access Denied</h1>
        <p className="mt-2 text-xs text-slate-400">
          Your assigned roles do not grant access to this resource.
          {requiredPermission && (
            <>
              {" "}
              Required permission:{" "}
              <code className="font-mono text-slate-200">{requiredPermission}</code>.
            </>
          )}
        </p>
        <Link
          to="/dashboard"
          className="mt-5 inline-flex rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
        >
          Return to Dashboard
        </Link>
      </SurfaceCard>
    </div>
  );
}
