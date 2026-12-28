import { Link } from "react-router-dom";
import { SurfaceCard } from "@/components/ui/SurfaceCard";

export function NotFoundPage() {
  return (
    <div className="mx-auto max-w-md py-12 text-center">
      <SurfaceCard>
        <p className="font-mono text-xs uppercase tracking-widest text-cyan-400">HTTP 404</p>
        <h1 className="mt-2 text-xl font-semibold text-white">Page not found</h1>
        <p className="mt-2 text-xs text-slate-400">
          The requested route does not exist in CyberTrace AI.
        </p>
        <Link
          to="/"
          className="mt-5 inline-flex rounded-lg bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 transition hover:bg-cyan-400"
        >
          Return to Overview
        </Link>
      </SurfaceCard>
    </div>
  );
}
