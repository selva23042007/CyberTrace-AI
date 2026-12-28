import { useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  Network,
  RefreshCw,
  Search,
  XCircle,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import {
  intelligenceApi,
  type GraphEdge,
  type GraphNode,
} from "@/features/intelligence/intelligenceApi";
import { ApiClientError } from "@/lib/api-client";

const NODE_COLORS: Record<string, string> = {
  case: "#22d3ee",
  connected_account: "#818cf8",
  conversation: "#38bdf8",
  message: "#94a3b8",
  indicator: "#fbbf24",
  profile: "#34d399",
  evidence: "#a78bfa",
};

const EDGE_COLORS: Record<string, string> = {
  exact: "#34d399",
  normalized_exact: "#10b981",
  possible_similarity: "#fbbf24",
  contradictory: "#f43f5e",
};

type IntelTab = "graph" | "patterns" | "profiles";

export function IntelligencePage() {
  const { caseId = "" } = useParams<{ caseId: string }>();
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<IntelTab>("graph");
  const [search, setSearch] = useState("");
  const [indicatorTypeFilter, setIndicatorTypeFilter] = useState("");
  const [reviewStatusFilter, setReviewStatusFilter] = useState("");
  const [zoom, setZoom] = useState(1);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [selectedEdge, setSelectedEdge] = useState<GraphEdge | null>(null);
  const [reviewComment, setReviewComment] = useState("");
  const [actionError, setActionError] = useState<string | null>(null);

  const graphQuery = useQuery({
    queryKey: ["intelligence", caseId, "graph", indicatorTypeFilter, reviewStatusFilter],
    queryFn: async () =>
      (
        await intelligenceApi.getGraph(caseId, {
          indicator_type: indicatorTypeFilter || undefined,
          review_status: reviewStatusFilter || undefined,
        })
      ).data,
    enabled: Boolean(caseId),
  });

  const patternsQuery = useQuery({
    queryKey: ["intelligence", caseId, "patterns"],
    queryFn: async () => (await intelligenceApi.getPatterns(caseId)).data,
    enabled: Boolean(caseId),
  });

  const relDetailQuery = useQuery({
    queryKey: ["intelligence", "relationship", selectedEdge?.source_id],
    queryFn: async () => (await intelligenceApi.getRelationship(selectedEdge!.source_id)).data,
    enabled: Boolean(selectedEdge && selectedEdge.source_table === "relationships"),
  });

  const correlateMutation = useMutation({
    mutationFn: () => intelligenceApi.correlate(caseId),
    onSuccess: () => {
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ["intelligence", caseId] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Correlation failed.");
    },
  });

  const reviewRelMutation = useMutation({
    mutationFn: ({
      relId,
      decision,
    }: {
      relId: string;
      decision: "approved" | "rejected" | "requires_revision";
    }) => intelligenceApi.reviewRelationship(relId, decision, reviewComment),
    onSuccess: () => {
      setReviewComment("");
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ["intelligence", caseId] });
      queryClient.invalidateQueries({
        queryKey: ["intelligence", "relationship", selectedEdge?.source_id],
      });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Review failed.");
    },
  });

  const reviewPatternMutation = useMutation({
    mutationFn: ({
      patternId,
      decision,
    }: {
      patternId: string;
      decision: "approved" | "rejected" | "requires_revision";
    }) => intelligenceApi.reviewPattern(caseId, patternId, decision, reviewComment),
    onSuccess: () => {
      setReviewComment("");
      queryClient.invalidateQueries({ queryKey: ["intelligence", caseId, "patterns"] });
    },
  });

  const filteredNodes = useMemo(() => {
    const nodes = graphQuery.data?.nodes ?? [];
    const term = search.trim().toLowerCase();
    if (!term) return nodes;
    return nodes.filter(
      (n) => n.label.toLowerCase().includes(term) || n.node_type.toLowerCase().includes(term),
    );
  }, [graphQuery.data?.nodes, search]);

  const positions = useMemo(() => {
    const map = new Map<string, { x: number; y: number }>();
    const count = Math.max(1, filteredNodes.length);
    const radius = Math.min(240, Math.max(120, count * 18));
    filteredNodes.forEach((node, idx) => {
      if (node.node_type === "case") {
        map.set(node.id, { x: 340, y: 240 });
      } else {
        const angle = (2 * Math.PI * idx) / count;
        map.set(node.id, {
          x: 340 + Math.cos(angle) * radius,
          y: 240 + Math.sin(angle) * (radius * 0.78),
        });
      }
    });
    return map;
  }, [filteredNodes]);

  const visibleEdges = useMemo(() => {
    const ids = new Set(filteredNodes.map((n) => n.id));
    return (graphQuery.data?.edges ?? []).filter((e) => ids.has(e.source) && ids.has(e.target));
  }, [graphQuery.data?.edges, filteredNodes]);

  const profileNodes = useMemo(
    () => (graphQuery.data?.nodes ?? []).filter((n) => n.node_type === "profile"),
    [graphQuery.data?.nodes],
  );

  if (graphQuery.isLoading) {
    return <p className="text-xs text-slate-400">Loading intelligence graph...</p>;
  }
  if (graphQuery.isError || !graphQuery.data) {
    return (
      <ErrorBanner
        title="Intelligence Graph unavailable"
        message={
          graphQuery.error instanceof ApiClientError
            ? graphQuery.error.message
            : "Could not load persisted intelligence graph."
        }
      />
    );
  }

  const s = graphQuery.data.summary;
  const patternCount = patternsQuery.data?.length ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex flex-col justify-between gap-3 sm:flex-row sm:items-end">
        <div>
          <Link
            to={`/cases/${caseId}`}
            className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-cyan-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Back to Case
          </Link>
          <h1 className="mt-1 flex items-center gap-2 text-2xl font-semibold text-white">
            <Network className="h-6 w-6 text-cyan-400" aria-hidden="true" />
            Intelligence Graph & Correlation
          </h1>
          <p className="mt-1 text-xs text-slate-400">
            Persisted PostgreSQL provenance graph. All correlations require investigator review.
          </p>
        </div>
        {hasPermission("indicators.manage") && (
          <button
            type="button"
            disabled={correlateMutation.isPending}
            onClick={() => correlateMutation.mutate()}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            {correlateMutation.isPending ? "Correlating..." : "Run Correlation"}
          </button>
        )}
      </div>

      {actionError && <ErrorBanner title="Action failed" message={actionError} />}

      {/* Overview KPI Strip */}
      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        {[
          { label: "Indicators", value: s.indicators_count, tone: "text-amber-300" },
          { label: "Conversations", value: s.conversations_count, tone: "text-cyan-300" },
          { label: "Exact Matches", value: s.exact_matches, tone: "text-emerald-300" },
          { label: "Similarities", value: s.similarity_candidates, tone: "text-amber-200" },
          { label: "Pending Reviews", value: s.pending_reviews, tone: "text-rose-300" },
          { label: "Fraud Patterns", value: patternCount, tone: "text-violet-300" },
        ].map((kpi) => (
          <div
            key={kpi.label}
            className="rounded-xl border border-slate-800 bg-slate-900/70 p-3 text-center"
          >
            <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
              {kpi.label}
            </p>
            <p className={`mt-1 font-mono text-2xl font-semibold ${kpi.tone}`}>{kpi.value}</p>
          </div>
        ))}
      </div>

      {/* Tabs */}
      <div className="flex gap-2 border-b border-slate-800 pb-2">
        {(["graph", "patterns", "profiles"] as IntelTab[]).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize ${
              tab === t
                ? "bg-cyan-500/15 text-cyan-200 ring-1 ring-inset ring-cyan-500/30"
                : "text-slate-400 hover:bg-slate-800 hover:text-white"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "graph" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <SurfaceCard title="Interactive Relationship Graph" className="lg:col-span-2">
            <div className="mb-3 flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[160px]">
                <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-500" />
                <input
                  aria-label="Search graph nodes"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filter nodes..."
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 py-1.5 pl-8 pr-3 text-xs text-slate-100"
                />
              </div>
              <select
                aria-label="Filter by indicator type"
                value={indicatorTypeFilter}
                onChange={(e) => setIndicatorTypeFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
              >
                <option value="">All indicator types</option>
                <option value="name">Name</option>
                <option value="email">Email</option>
                <option value="phone">Phone</option>
                <option value="upi_id">UPI ID</option>
                <option value="website">Website</option>
                <option value="domain">Domain</option>
              </select>
              <select
                aria-label="Filter by review status"
                value={reviewStatusFilter}
                onChange={(e) => setReviewStatusFilter(e.target.value)}
                className="rounded-lg border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
              >
                <option value="">All review states</option>
                <option value="pending_review">Pending review</option>
                <option value="approved">Approved</option>
                <option value="rejected">Rejected</option>
              </select>
              <button
                type="button"
                aria-label="Zoom in"
                onClick={() => setZoom((z) => Math.min(2, z + 0.2))}
                className="rounded border border-slate-700 p-1.5 text-slate-300"
              >
                <ZoomIn className="h-3.5 w-3.5" />
              </button>
              <button
                type="button"
                aria-label="Zoom out"
                onClick={() => setZoom((z) => Math.max(0.5, z - 0.2))}
                className="rounded border border-slate-700 p-1.5 text-slate-300"
              >
                <ZoomOut className="h-3.5 w-3.5" />
              </button>
            </div>

            <div className="overflow-auto rounded-lg border border-slate-800 bg-slate-950">
              <svg
                viewBox="0 0 680 480"
                className="h-[420px] w-full"
                role="img"
                aria-label="Case intelligence relationship graph"
              >
                <g transform={`scale(${zoom})`}>
                  {visibleEdges.map((edge) => {
                    const p1 = positions.get(edge.source);
                    const p2 = positions.get(edge.target);
                    if (!p1 || !p2) return null;
                    const stroke =
                      (edge.match_type && EDGE_COLORS[edge.match_type]) || "#475569";
                    return (
                      <line
                        key={edge.id}
                        x1={p1.x}
                        y1={p1.y}
                        x2={p2.x}
                        y2={p2.y}
                        stroke={stroke}
                        strokeWidth={selectedEdge?.id === edge.id ? 3 : 1.5}
                        strokeOpacity={0.85}
                        className="cursor-pointer"
                        onClick={() => {
                          setSelectedEdge(edge);
                          setSelectedNode(null);
                        }}
                      />
                    );
                  })}
                  {filteredNodes.map((node) => {
                    const pos = positions.get(node.id);
                    if (!pos) return null;
                    const color = NODE_COLORS[node.node_type] ?? "#94a3b8";
                    return (
                      <g
                        key={node.id}
                        transform={`translate(${pos.x}, ${pos.y})`}
                        className="cursor-pointer"
                        onClick={() => {
                          setSelectedNode(node);
                          setSelectedEdge(null);
                        }}
                      >
                        <circle
                          r={node.node_type === "case" ? 18 : 11}
                          fill={color}
                          fillOpacity={0.25}
                          stroke={color}
                          strokeWidth={selectedNode?.id === node.id ? 3 : 1.5}
                        />
                        <text
                          y={node.node_type === "case" ? 28 : 22}
                          textAnchor="middle"
                          fill="#cbd5e1"
                          fontSize="9"
                          className="font-mono"
                        >
                          {node.label.slice(0, 22)}
                        </text>
                      </g>
                    );
                  })}
                </g>
              </svg>
            </div>
          </SurfaceCard>

          <SurfaceCard title="Inspector & Review" subtitle="Select any node or edge">
            {!selectedNode && !selectedEdge && (
              <p className="text-xs text-slate-500">
                Click a graph node or relationship edge to inspect source provenance and review
                status.
              </p>
            )}

            {selectedNode && (
              <div className="space-y-2 text-xs">
                <StatusBadge tone="cyan">{selectedNode.node_type}</StatusBadge>
                <p className="font-medium text-slate-100">{selectedNode.label}</p>
                <p className="font-mono text-[10px] text-slate-500">
                  {selectedNode.source_table}:{selectedNode.source_id}
                </p>
                <pre className="max-h-60 overflow-auto rounded bg-slate-950 p-2 font-mono text-[10px] text-slate-300">
                  {JSON.stringify(selectedNode.metadata, null, 2)}
                </pre>
              </div>
            )}

            {selectedEdge && (
              <div className="space-y-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <StatusBadge tone="amber">{selectedEdge.label}</StatusBadge>
                  {selectedEdge.review_status && (
                    <StatusBadge tone="slate">{selectedEdge.review_status}</StatusBadge>
                  )}
                </div>
                {relDetailQuery.data && (
                  <>
                    <p className="text-slate-300">{relDetailQuery.data.explanation}</p>
                    <p className="font-mono text-[11px] text-slate-400">
                      Confidence: {relDetailQuery.data.confidence_score}
                    </p>
                    {relDetailQuery.data.contradicting_evidence.length > 0 && (
                      <div className="rounded border border-rose-500/30 bg-rose-950/20 p-2 text-rose-200">
                        <p className="font-medium">Contradicting Evidence</p>
                        {relDetailQuery.data.contradicting_evidence.map((c, idx) => (
                          <p key={idx} className="mt-1">
                            {c}
                          </p>
                        ))}
                      </div>
                    )}
                    {hasPermission("relationships.review") && (
                      <div className="space-y-2 pt-2">
                        <input
                          aria-label="Review comment"
                          value={reviewComment}
                          onChange={(e) => setReviewComment(e.target.value)}
                          placeholder="Review rationale..."
                          className="w-full rounded border border-slate-700 bg-slate-950 px-2.5 py-1.5 text-xs text-slate-100"
                        />
                        <div className="flex flex-wrap gap-2">
                          <button
                            type="button"
                            onClick={() =>
                              reviewRelMutation.mutate({
                                relId: selectedEdge.source_id,
                                decision: "approved",
                              })
                            }
                            className="inline-flex items-center gap-1 rounded bg-emerald-500/20 px-2.5 py-1 text-emerald-200"
                          >
                            <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              reviewRelMutation.mutate({
                                relId: selectedEdge.source_id,
                                decision: "rejected",
                              })
                            }
                            className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2.5 py-1 text-rose-200"
                          >
                            <XCircle className="h-3.5 w-3.5" /> Reject
                          </button>
                          <button
                            type="button"
                            onClick={() =>
                              reviewRelMutation.mutate({
                                relId: selectedEdge.source_id,
                                decision: "requires_revision",
                              })
                            }
                            className="rounded border border-amber-500/40 px-2.5 py-1 text-amber-200"
                          >
                            Needs Revision
                          </button>
                        </div>
                      </div>
                    )}
                  </>
                )}
              </div>
            )}
          </SurfaceCard>
        </div>
      )}

      {tab === "patterns" && (
        <div className="space-y-3">
          {patternsQuery.data?.map((pat) => (
            <SurfaceCard
              key={pat.pattern_id}
              title={pat.title}
              subtitle={`Confidence assessment: ${pat.confidence_assessment} (not a verified probability)`}
              action={<StatusBadge tone="amber">{pat.review_status}</StatusBadge>}
            >
              <div className="space-y-2 text-xs text-slate-300">
                <p>{pat.ai_interpretation}</p>
                <p className="font-mono text-[11px] text-slate-400">
                  Signals: {pat.matched_signals.join(", ")}
                </p>
                {hasPermission("relationships.review") && (
                  <div className="flex gap-2 pt-2">
                    <button
                      type="button"
                      onClick={() =>
                        reviewPatternMutation.mutate({
                          patternId: pat.pattern_id,
                          decision: "approved",
                        })
                      }
                      className="rounded bg-emerald-500/20 px-2.5 py-1 text-emerald-200"
                    >
                      Approve Pattern
                    </button>
                    <button
                      type="button"
                      onClick={() =>
                        reviewPatternMutation.mutate({
                          patternId: pat.pattern_id,
                          decision: "rejected",
                        })
                      }
                      className="rounded bg-rose-500/20 px-2.5 py-1 text-rose-200"
                    >
                      Reject Pattern
                    </button>
                  </div>
                )}
              </div>
            </SurfaceCard>
          ))}
          {patternsQuery.data?.length === 0 && (
            <p className="text-xs text-slate-500">
              No fraud-pattern indicators observed in current case records.
            </p>
          )}
        </div>
      )}

      {tab === "profiles" && (
        <div className="space-y-3">
          {profileNodes.map((prof) => (
            <SurfaceCard
              key={prof.id}
              title={prof.label}
              subtitle="Investigation lead — NOT a confirmed identity"
              action={
                <StatusBadge tone="amber">
                  {String(prof.metadata.verification_status ?? "unverified")}
                </StatusBadge>
              }
            >
              <p className="text-xs text-slate-300">
                {String(prof.metadata.summary ?? "No summary available.")}
              </p>
            </SurfaceCard>
          ))}
          {profileNodes.length === 0 && (
            <p className="text-xs text-slate-500">No investigation lead profiles generated yet.</p>
          )}
        </div>
      )}
    </div>
  );
}
