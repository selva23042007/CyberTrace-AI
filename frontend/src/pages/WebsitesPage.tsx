import { useQuery } from "@tanstack/react-query";
import { Globe } from "lucide-react";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { websitesApi } from "@/features/websites/websitesApi";

export function WebsitesPage() {
  const statusQuery = useQuery({
    queryKey: ["website-adapters", "status"],
    queryFn: async () => (await websitesApi.getAdaptersStatus()).data,
  });

  const adaptersQuery = useQuery({
    queryKey: ["website-adapters", "list"],
    queryFn: async () => (await websitesApi.listAdapters()).data,
  });

  const pw = statusQuery.data?.playwright;

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
          Authorized Synthetic Web Environments
        </p>
        <h1 className="mt-1 flex items-center gap-2 text-2xl font-semibold text-white">
          <Globe className="h-6 w-6 text-cyan-400" aria-hidden="true" />
          Website Intelligence & Adapters
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Controlled browser automation restricted to explicitly allowlisted synthetic e-commerce
          test websites. SSRF guards block localhost, private IPs, and cloud metadata endpoints.
        </p>
      </div>

      {pw && (
        <SurfaceCard
          title="Playwright Browser Engine"
          subtitle={pw.engine}
          action={
            <StatusBadge tone={pw.installed ? "emerald" : "amber"}>
              {pw.status.replace(/_/g, " ").toUpperCase()}
            </StatusBadge>
          }
        >
          <p className="text-xs text-slate-300">
            {pw.installed
              ? "Chromium headless automation is available."
              : `Open-source Playwright is not installed yet. Run: ${pw.install_hint}`}
          </p>
        </SurfaceCard>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        {adaptersQuery.data?.map((a) => (
          <SurfaceCard
            key={a.adapter_id}
            title={a.display_name}
            subtitle={a.target_domain}
            action={<StatusBadge tone={a.available ? "emerald" : "slate"}>READY</StatusBadge>}
          >
            <p className="text-xs text-slate-300">{a.layout_description}</p>
            <p className="mt-2 font-mono text-[10px] text-slate-500">
              adapter_id: {a.adapter_id}
            </p>
          </SurfaceCard>
        ))}
      </div>
    </div>
  );
}
