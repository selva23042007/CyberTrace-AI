import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckCircle2, Plug, RefreshCw, Send, Sparkles, XCircle } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { connectorsApi, type OutboundQueueItem } from "@/features/connectors/connectorsApi";
import { apiRequest, ApiClientError } from "@/lib/api-client";

const STATE_TONE: Record<string, "emerald" | "cyan" | "amber" | "rose" | "slate"> = {
  connected: "emerald",
  configured: "cyan",
  awaiting_authorization: "amber",
  not_configured: "amber",
  not_created: "slate",
  disconnected: "slate",
  error: "rose",
  unavailable: "rose",
};

const QUEUE_TONE: Record<string, "emerald" | "cyan" | "amber" | "rose"> = {
  pending: "amber",
  approved: "cyan",
  rejected: "rose",
  sent: "emerald",
};

export function ConnectorsPage() {
  const { hasPermission } = useAuth();
  const queryClient = useQueryClient();
  const [selectedId, setSelectedId] = useState<string>("telegram");
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [reviewComments, setReviewComments] = useState<Record<string, string>>({});
  const [selectedQueueItem, setSelectedQueueItem] = useState<OutboundQueueItem | null>(null);
  const [sendRecipient, setSendRecipient] = useState("");
  const [sendTarget, setSendTarget] = useState<OutboundQueueItem | null>(null);

  const canManage = hasPermission("system.connectors.manage");
  const canReview = hasPermission("relationships.review");
  const canSend = hasPermission("conversations.manage");

  const listQuery = useQuery({
    queryKey: ["connectors"],
    queryFn: async () => (await connectorsApi.list()).data,
  });

  const llmStatusQuery = useQuery({
    queryKey: ["ai", "provider", "status"],
    queryFn: async () =>
      (
        await apiRequest<{
          provider: string;
          model: string | null;
          is_configured: boolean;
          note: string;
        }>("/ai/provider/status")
      ).data,
  });

  const queueQuery = useQuery({
    queryKey: ["connectors", "outbound-queue"],
    queryFn: async () => (await connectorsApi.getOutboundQueue()).data,
    enabled: hasPermission("conversations.read"),
  });

  const eventsQuery = useQuery({
    queryKey: ["connectors", selectedId, "events"],
    queryFn: async () => (await connectorsApi.listEvents(selectedId)).data,
    enabled: Boolean(selectedId && canManage),
  });

  const validateMutation = useMutation({
    mutationFn: (id: string) => connectorsApi.validate(id),
    onSuccess: (res) => {
      setActionErr(null);
      setActionMsg(`${res.data.connector_id}: ${res.data.detail}`);
      queryClient.invalidateQueries({ queryKey: ["connectors"] });
    },
  });

  const connectMutation = useMutation({
    mutationFn: (id: string) => connectorsApi.connect(id),
    onSuccess: (res) => {
      setActionErr(null);
      setActionMsg(`${res.data.display_name}: ${res.data.detail}`);
      queryClient.invalidateQueries({ queryKey: ["connectors"] });
    },
  });

  const approveMutation = useMutation({
    mutationFn: ({ id, comment }: { id: string; comment: string }) =>
      connectorsApi.approveMessage(id, comment),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg("Reply approved. Use the separate Send button when ready.");
      queryClient.invalidateQueries({ queryKey: ["connectors", "outbound-queue"] });
    },
    onError: (err) => {
      setActionErr(err instanceof ApiClientError ? err.message : "Approval failed.");
    },
  });

  const rejectMutation = useMutation({
    mutationFn: ({ id, comment }: { id: string; comment: string }) =>
      connectorsApi.rejectMessage(id, comment),
    onSuccess: () => {
      setActionErr(null);
      setActionMsg("Reply rejected and blocked from sending.");
      queryClient.invalidateQueries({ queryKey: ["connectors", "outbound-queue"] });
    },
    onError: (err) => {
      setActionErr(err instanceof ApiClientError ? err.message : "Rejection failed.");
    },
  });

  const sendMutation = useMutation({
    mutationFn: ({ id, recipient }: { id: string; recipient: string }) =>
      connectorsApi.sendMessage(id, "telegram", recipient.trim()),
    onSuccess: (res) => {
      setSendTarget(null);
      setSendRecipient("");
      setActionErr(null);
      setActionMsg(`Telegram delivery status: ${res.data.state} (${res.data.detail})`);
      queryClient.invalidateQueries({ queryKey: ["connectors", "outbound-queue"] });
    },
    onError: (err) => {
      setActionErr(err instanceof ApiClientError ? err.message : "Send failed.");
    },
  });

  const counts = queueQuery.data?.counts ?? { pending: 0, approved: 0, rejected: 0, sent: 0 };

  return (
    <div className="space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
          Platform Integrations
        </p>
        <h1 className="mt-1 flex items-center gap-2 text-2xl font-semibold text-white">
          <Plug className="h-6 w-6 text-cyan-400" aria-hidden="true" />
          Connector Management
        </h1>
        <p className="mt-1 text-sm text-slate-400">
          Official Telegram Bot API and authorized synthetic harnesses. Secrets are never displayed
          or stored in the browser.
        </p>
      </div>

      {actionMsg && (
        <div className="rounded-lg border border-cyan-500/30 bg-cyan-950/30 px-4 py-2 text-xs text-cyan-100">
          {actionMsg}
        </div>
      )}
      {actionErr && <ErrorBanner title="Action failed" message={actionErr} />}

      {llmStatusQuery.data && (
        <SurfaceCard
          title="OpenRouter AI Provider"
          subtitle={`Model: ${llmStatusQuery.data.model ?? "unconfigured"} (strict free-only)`}
          action={
            <StatusBadge tone={llmStatusQuery.data.is_configured ? "emerald" : "amber"}>
              {llmStatusQuery.data.is_configured ? "CONFIGURED" : "NOT CONFIGURED"}
            </StatusBadge>
          }
        >
          <div className="flex items-start gap-2 text-xs text-slate-300">
            <Sparkles className="mt-0.5 h-4 w-4 shrink-0 text-cyan-400" aria-hidden="true" />
            <p>{llmStatusQuery.data.note}</p>
          </div>
        </SurfaceCard>
      )}

      {listQuery.isError && (
        <ErrorBanner
          message={
            listQuery.error instanceof ApiClientError
              ? listQuery.error.message
              : "Could not load connectors."
          }
        />
      )}

      <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
        {listQuery.data?.map((conn) => (
          <SurfaceCard
            key={conn.connector_id}
            title={conn.display_name}
            subtitle={`v${conn.version} • ${conn.platform}`}
            action={
              <StatusBadge tone={STATE_TONE[conn.state] ?? "slate"}>
                {conn.state.replace(/_/g, " ").toUpperCase()}
              </StatusBadge>
            }
          >
            <div className="space-y-2 text-xs text-slate-300">
              <p>{conn.detail}</p>
              <p className="text-[11px] text-slate-400">{conn.setup_requirements}</p>
              <div className="flex flex-wrap gap-1 pt-1">
                {conn.capabilities.map((cap) => (
                  <span
                    key={cap}
                    className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-slate-300"
                  >
                    {cap}
                  </span>
                ))}
              </div>
              <div className="flex flex-wrap gap-2 pt-2">
                {canManage && (
                  <>
                    <button
                      type="button"
                      onClick={() => validateMutation.mutate(conn.connector_id)}
                      className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200 hover:bg-slate-800"
                    >
                      Validate
                    </button>
                    {conn.configured && (
                      <button
                        type="button"
                        onClick={() => connectMutation.mutate(conn.connector_id)}
                        className="inline-flex items-center gap-1 rounded border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-[11px] text-cyan-200"
                      >
                        <RefreshCw className="h-3 w-3" /> Connect
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={() => setSelectedId(conn.connector_id)}
                      className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                    >
                      View Events
                    </button>
                  </>
                )}
              </div>
            </div>
          </SurfaceCard>
        ))}
      </div>

      {/* Outbound Approval Queue */}
      {hasPermission("conversations.read") && (
        <SurfaceCard
          title="Outbound Approval Queue"
          subtitle="Approval and Sending are strictly separate investigator actions."
        >
          <div className="mb-4 grid gap-3 sm:grid-cols-4">
            {[
              { label: "Pending Approval", value: counts.pending, tone: "text-amber-300" },
              { label: "Approved", value: counts.approved, tone: "text-cyan-300" },
              { label: "Rejected", value: counts.rejected, tone: "text-rose-300" },
              { label: "Successfully Sent", value: counts.sent, tone: "text-emerald-300" },
            ].map((kpi) => (
              <div
                key={kpi.label}
                className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-center"
              >
                <p className="font-mono text-[10px] uppercase tracking-wider text-slate-400">
                  {kpi.label}
                </p>
                <p className={`mt-1 font-mono text-2xl font-semibold ${kpi.tone}`}>{kpi.value}</p>
              </div>
            ))}
          </div>

          <div className="space-y-3 text-xs">
            {queueQuery.data?.items.map((item) => (
              <div
                key={item.message_id}
                className="space-y-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="font-mono text-cyan-300">{item.case_reference}</span>
                    <span className="font-mono text-slate-400">
                      conv: {item.external_conversation_id}
                    </span>
                    <StatusBadge tone={QUEUE_TONE[item.status] ?? "amber"}>
                      {item.status.toUpperCase()}
                    </StatusBadge>
                  </div>
                  <span className="font-mono text-[10px] text-slate-500">
                    {new Date(item.sent_at).toLocaleString()}
                  </span>
                </div>

                {item.incoming_message && (
                  <p className="rounded bg-slate-900 px-2.5 py-1.5 text-slate-400">
                    <span className="font-mono text-[10px] uppercase text-slate-500">
                      Incoming ({item.incoming_sender ?? "participant"}):{" "}
                    </span>
                    {item.incoming_message}
                  </p>
                )}

                <p className="text-slate-100">
                  <span className="font-mono text-[10px] uppercase text-cyan-400">
                    Proposed Reply:{" "}
                  </span>
                  {item.proposed_reply}
                </p>

                <div className="flex flex-wrap items-center gap-2 pt-1">
                  <button
                    type="button"
                    onClick={() => setSelectedQueueItem(item)}
                    className="rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-300"
                  >
                    View Details
                  </button>

                  {item.status === "pending" && canReview && (
                    <>
                      <input
                        aria-label={`Review comment for ${item.message_id}`}
                        value={reviewComments[item.message_id] ?? ""}
                        onChange={(e) =>
                          setReviewComments((prev) => ({
                            ...prev,
                            [item.message_id]: e.target.value,
                          }))
                        }
                        placeholder="Review comment..."
                        className="rounded border border-slate-700 bg-slate-950 px-2 py-1 text-[11px] text-slate-100"
                      />
                      <button
                        type="button"
                        disabled={approveMutation.isPending}
                        onClick={() =>
                          approveMutation.mutate({
                            id: item.message_id,
                            comment: reviewComments[item.message_id] ?? "",
                          })
                        }
                        className="inline-flex items-center gap-1 rounded bg-emerald-500/20 px-2.5 py-1 text-[11px] text-emerald-200"
                      >
                        <CheckCircle2 className="h-3.5 w-3.5" /> Approve
                      </button>
                      <button
                        type="button"
                        disabled={rejectMutation.isPending}
                        onClick={() =>
                          rejectMutation.mutate({
                            id: item.message_id,
                            comment: reviewComments[item.message_id] ?? "",
                          })
                        }
                        className="inline-flex items-center gap-1 rounded bg-rose-500/20 px-2.5 py-1 text-[11px] text-rose-200"
                      >
                        <XCircle className="h-3.5 w-3.5" /> Reject
                      </button>
                    </>
                  )}

                  {item.status === "approved" && canSend && (
                    <button
                      type="button"
                      onClick={() => {
                        setSendTarget(item);
                        setSendRecipient(item.external_conversation_id);
                      }}
                      className="inline-flex items-center gap-1 rounded bg-cyan-500 px-2.5 py-1 text-[11px] font-semibold text-slate-950"
                    >
                      <Send className="h-3.5 w-3.5" /> Send via Telegram
                    </button>
                  )}
                </div>
              </div>
            ))}
            {queueQuery.data?.items.length === 0 && (
              <p className="text-slate-500">No proposed outbound replies in the queue.</p>
            )}
          </div>
        </SurfaceCard>
      )}

      {selectedQueueItem && (
        <SurfaceCard
          title={`Message Details — ${selectedQueueItem.case_reference}`}
          action={
            <button
              type="button"
              onClick={() => setSelectedQueueItem(null)}
              className="text-xs text-slate-400 hover:text-white"
            >
              Close
            </button>
          }
        >
          <pre className="max-h-60 overflow-auto rounded bg-slate-950 p-3 font-mono text-[10px] text-slate-300">
            {JSON.stringify(selectedQueueItem, null, 2)}
          </pre>
        </SurfaceCard>
      )}

      {sendTarget && (
        <SurfaceCard
          title="Confirm Telegram Send"
          subtitle="Requires explicit investigator confirmation. Sent strictly to allowlisted test chat IDs."
        >
          <div className="space-y-3 text-xs">
            <p className="text-slate-200">{sendTarget.proposed_reply}</p>
            <input
              aria-label="Allowlisted Telegram chat ID"
              value={sendRecipient}
              onChange={(e) => setSendRecipient(e.target.value)}
              placeholder="Allowlisted test chat ID"
              className="w-full rounded border border-slate-700 bg-slate-950 px-3 py-1.5 font-mono text-slate-100"
            />
            <div className="flex gap-2">
              <button
                type="button"
                disabled={sendMutation.isPending || !sendRecipient.trim()}
                onClick={() =>
                  sendMutation.mutate({ id: sendTarget.message_id, recipient: sendRecipient })
                }
                className="rounded bg-cyan-500 px-3.5 py-1.5 font-semibold text-slate-950 disabled:opacity-50"
              >
                {sendMutation.isPending ? "Sending..." : "Confirm & Send"}
              </button>
              <button
                type="button"
                onClick={() => setSendTarget(null)}
                className="rounded border border-slate-700 px-3.5 py-1.5 text-slate-300"
              >
                Cancel
              </button>
            </div>
          </div>
        </SurfaceCard>
      )}

      {canManage && (
        <SurfaceCard
          title={`Event Monitor — ${selectedId}`}
          subtitle="Idempotent inbound connector events (secrets & raw payloads excluded)"
        >
          <div className="space-y-2 text-xs">
            {eventsQuery.data?.items.map((ev) => (
              <div
                key={ev.id}
                className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/70 p-2.5"
              >
                <div>
                  <span className="font-mono text-cyan-300">{ev.event_type}</span>
                  <span className="ml-2 font-mono text-slate-400">
                    ext: {ev.external_event_id}
                  </span>
                </div>
                <div className="flex items-center gap-2">
                  <StatusBadge tone="emerald">{ev.processing_status}</StatusBadge>
                  <span className="font-mono text-[10px] text-slate-500">
                    {new Date(ev.received_at).toLocaleString()}
                  </span>
                </div>
              </div>
            ))}
            {eventsQuery.data?.items.length === 0 && (
              <p className="text-slate-500">No events recorded for this connector yet.</p>
            )}
          </div>
        </SurfaceCard>
      )}
    </div>
  );
}
