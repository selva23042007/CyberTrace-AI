import { useState, type ChangeEvent, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import {
  ArrowLeft,
  CheckCircle2,
  Download,
  Pause,
  Play,
  ShieldCheck,
  Square,
  Upload,
} from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { useAuth } from "@/features/auth/AuthContext";
import { casesApi } from "@/features/cases/casesApi";
import { conversationsApi } from "@/features/conversations/conversationsApi";
import { evidenceApi, type EvidenceItem } from "@/features/evidence/evidenceApi";
import { ApiClientError } from "@/lib/api-client";
import type { CaseStatus } from "@/types/cases";

type TabKey = "overview" | "notes" | "conversations" | "evidence" | "activity";

const NEXT_VALID_STATUSES: Record<string, CaseStatus[]> = {
  draft: ["open"],
  open: ["under_investigation", "on_hold"],
  under_investigation: ["pending_review", "on_hold"],
  pending_review: ["under_investigation", "closed"],
  on_hold: ["open", "under_investigation"],
  closed: ["under_investigation", "archived"],
  archived: [],
};

const INTEGRITY_TONE: Record<string, "emerald" | "amber" | "rose" | "slate"> = {
  verified: "emerald",
  recorded: "amber",
  mismatch: "rose",
  unavailable: "rose",
};

export function CaseDetailPage() {
  const { caseId = "" } = useParams<{ caseId: string }>();
  const { accessToken, hasPermission } = useAuth();
  const queryClient = useQueryClient();

  const [tab, setTab] = useState<TabKey>("overview");
  const [noteContent, setNoteContent] = useState("");
  const [statusReason, setStatusReason] = useState("");
  const [selectedConversationId, setSelectedConversationId] = useState<string | null>(null);
  const [selectedEvidence, setSelectedEvidence] = useState<EvidenceItem | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const caseQuery = useQuery({
    queryKey: ["case", caseId],
    queryFn: async () => (await casesApi.getById(caseId)).data,
    enabled: Boolean(caseId),
  });

  const notesQuery = useQuery({
    queryKey: ["case", caseId, "notes"],
    queryFn: async () => (await casesApi.listNotes(caseId)).data,
    enabled: Boolean(caseId) && tab === "notes",
  });

  const convsQuery = useQuery({
    queryKey: ["case", caseId, "conversations"],
    queryFn: async () => (await conversationsApi.listByCase(caseId)).data,
    enabled: Boolean(caseId) && tab === "conversations",
  });

  const messagesQuery = useQuery({
    queryKey: ["conversation", selectedConversationId, "messages"],
    queryFn: async () =>
      (await conversationsApi.listMessages(selectedConversationId!)).data,
    enabled: Boolean(selectedConversationId) && tab === "conversations",
  });

  const evidenceQuery = useQuery({
    queryKey: ["case", caseId, "evidence"],
    queryFn: async () => (await evidenceApi.listByCase(caseId)).data,
    enabled: Boolean(caseId) && tab === "evidence",
  });

  const verificationsQuery = useQuery({
    queryKey: ["evidence", selectedEvidence?.id, "verifications"],
    queryFn: async () =>
      (await evidenceApi.listVerifications(selectedEvidence!.id)).data,
    enabled: Boolean(selectedEvidence?.id) && tab === "evidence",
  });

  const activityQuery = useQuery({
    queryKey: ["case", caseId, "activity"],
    queryFn: async () => (await casesApi.getActivity(caseId)).data,
    enabled: Boolean(caseId) && tab === "activity",
  });

  const statusMutation = useMutation({
    mutationFn: (target: CaseStatus) => {
      if (target === "closed") {
        return casesApi.close(caseId, statusReason.trim() || "Closed by authorized reviewer");
      }
      if (target === "archived") {
        return casesApi.archive(caseId, statusReason.trim() || "Archived");
      }
      if (caseQuery.data?.status === "closed" && target === "under_investigation") {
        return casesApi.reopen(caseId, statusReason.trim() || "Reopened for further review");
      }
      return casesApi.changeStatus(caseId, target, statusReason.trim());
    },
    onSuccess: () => {
      setStatusReason("");
      setActionError(null);
      queryClient.invalidateQueries({ queryKey: ["case", caseId] });
      queryClient.invalidateQueries({ queryKey: ["case", caseId, "activity"] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Status transition failed.");
    },
  });

  const noteMutation = useMutation({
    mutationFn: () => casesApi.addNote(caseId, noteContent.trim(), "investigation_update"),
    onSuccess: () => {
      setNoteContent("");
      queryClient.invalidateQueries({ queryKey: ["case", caseId, "notes"] });
    },
  });

  const convAction = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "pause" | "resume" | "stop" }) =>
      conversationsApi[action](id),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case", caseId, "conversations"] });
    },
    onError: (err) => {
      setActionError(err instanceof ApiClientError ? err.message : "Conversation action failed.");
    },
  });

  const verifyMutation = useMutation({
    mutationFn: (evidenceId: string) => evidenceApi.verify(evidenceId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["case", caseId, "evidence"] });
      queryClient.invalidateQueries({
        queryKey: ["evidence", selectedEvidence?.id, "verifications"],
      });
    },
  });

  const handleFileUpload = async (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadError(null);
    try {
      await evidenceApi.upload(caseId, file, "artifact", accessToken);
      queryClient.invalidateQueries({ queryKey: ["case", caseId, "evidence"] });
    } catch (err) {
      setUploadError(err instanceof ApiClientError ? err.message : "Upload failed.");
    } finally {
      e.target.value = "";
    }
  };

  const handleNoteSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!noteContent.trim()) return;
    noteMutation.mutate();
  };

  if (caseQuery.isLoading) {
    return <p className="text-xs text-slate-400">Loading case workspace...</p>;
  }
  if (caseQuery.isError || !caseQuery.data) {
    return (
      <ErrorBanner
        title="Case unavailable"
        message={
          caseQuery.error instanceof ApiClientError
            ? caseQuery.error.message
            : "Could not load case details."
        }
      />
    );
  }

  const c = caseQuery.data;
  const nextStatuses = NEXT_VALID_STATUSES[c.status] ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
        <div>
          <Link
            to="/cases"
            className="inline-flex items-center gap-1 text-xs text-slate-400 hover:text-cyan-300"
          >
            <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" /> Back to Cases
          </Link>
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <span className="font-mono text-sm text-cyan-300">{c.case_reference}</span>
            <StatusBadge tone="cyan">{c.status.replace(/_/g, " ").toUpperCase()}</StatusBadge>
            <StatusBadge tone="amber">{c.priority.toUpperCase()}</StatusBadge>
          </div>
          <h1 className="mt-1 text-2xl font-semibold text-white">{c.title}</h1>
        </div>
        <div className="flex flex-wrap gap-2">
          {hasPermission("indicators.read") && (
            <Link
              to={`/cases/${caseId}/intelligence`}
              className="inline-flex items-center gap-2 rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3.5 py-2 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
            >
              Intelligence Graph
            </Link>
          )}
          {hasPermission("reports.read") && (
            <Link
              to={`/cases/${caseId}/reports`}
              className="inline-flex items-center gap-2 rounded-lg border border-violet-500/40 bg-violet-500/10 px-3.5 py-2 text-xs font-medium text-violet-200 hover:bg-violet-500/20"
            >
              Reports & Bundles
            </Link>
          )}
        </div>
      </div>

      {actionError && <ErrorBanner title="Action rejected" message={actionError} />}

      <div className="flex flex-wrap gap-2 border-b border-slate-800 pb-2">
        {(["overview", "notes", "conversations", "evidence", "activity"] as TabKey[]).map((t) => (
          <button
            key={t}
            type="button"
            onClick={() => setTab(t)}
            className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
              tab === t
                ? "bg-cyan-500/15 text-cyan-200 ring-1 ring-inset ring-cyan-500/30"
                : "text-slate-400 hover:bg-slate-800 hover:text-white"
            }`}
          >
            {t}
          </button>
        ))}
      </div>

      {tab === "overview" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <SurfaceCard title="Description & Scope" className="lg:col-span-2">
            <p className="text-sm leading-relaxed text-slate-300">
              {c.description || "No description provided."}
            </p>
            <div className="mt-4 flex flex-wrap gap-2">
              {c.tags.map((tag) => (
                <StatusBadge key={tag.id} tone="slate">
                  #{tag.name}
                </StatusBadge>
              ))}
            </div>
          </SurfaceCard>

          <SurfaceCard title="Lifecycle Transitions" subtitle={`Version ${c.version}`}>
            {nextStatuses.length === 0 ? (
              <p className="text-xs text-slate-500">No further transitions permitted.</p>
            ) : (
              <div className="space-y-3">
                <input
                  aria-label="Transition reason"
                  value={statusReason}
                  onChange={(e) => setStatusReason(e.target.value)}
                  placeholder="Reason (required for close/hold/reopen)"
                  className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
                />
                <div className="flex flex-wrap gap-2">
                  {nextStatuses.map((st) => (
                    <button
                      key={st}
                      type="button"
                      disabled={statusMutation.isPending}
                      onClick={() => statusMutation.mutate(st)}
                      className="rounded-lg border border-cyan-500/40 bg-cyan-500/10 px-3 py-1.5 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
                    >
                      → {st.replace(/_/g, " ")}
                    </button>
                  ))}
                </div>
              </div>
            )}
          </SurfaceCard>
        </div>
      )}

      {tab === "notes" && (
        <SurfaceCard title="Case Notes" subtitle="Authorship & edit revisions preserved">
          {hasPermission("cases.notes.create") && (
            <form onSubmit={handleNoteSubmit} className="mb-4 space-y-2">
              <textarea
                aria-label="New investigation note"
                rows={3}
                value={noteContent}
                onChange={(e) => setNoteContent(e.target.value)}
                placeholder="Record an authorized observation or update..."
                className="w-full rounded-lg border border-slate-700 bg-slate-950 p-3 text-xs text-slate-100"
              />
              <button
                type="submit"
                disabled={noteMutation.isPending || !noteContent.trim()}
                className="rounded-lg bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 disabled:opacity-50"
              >
                Add Note
              </button>
            </form>
          )}
          <div className="space-y-3">
            {notesQuery.data?.items.map((note) => (
              <div key={note.id} className="rounded-lg border border-slate-800 bg-slate-950/70 p-3">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <StatusBadge tone="slate">{note.note_type}</StatusBadge>
                  <span className="font-mono">
                    {new Date(note.created_at).toLocaleString()}
                  </span>
                </div>
                <p className="mt-2 text-xs text-slate-200">{note.content}</p>
              </div>
            ))}
            {notesQuery.data?.items.length === 0 && (
              <p className="text-xs text-slate-500">No notes yet.</p>
            )}
          </div>
        </SurfaceCard>
      )}

      {tab === "conversations" && (
        <div className="grid gap-4 lg:grid-cols-3">
          <SurfaceCard title="Conversations" className="lg:col-span-1">
            <div className="space-y-2">
              {convsQuery.data?.items.map((conv) => (
                <button
                  key={conv.id}
                  type="button"
                  onClick={() => setSelectedConversationId(conv.id)}
                  className={`w-full rounded-lg border p-3 text-left text-xs transition ${
                    selectedConversationId === conv.id
                      ? "border-cyan-500/50 bg-cyan-500/10"
                      : "border-slate-800 bg-slate-950/60 hover:bg-slate-800/40"
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-slate-200">
                      {conv.external_conversation_id}
                    </span>
                    <StatusBadge tone="cyan">{conv.conversation_status}</StatusBadge>
                  </div>
                  <div className="mt-2 flex gap-1.5">
                    {conv.conversation_status === "open" && hasPermission("conversations.pause") && (
                      <span
                        role="button"
                        tabIndex={0}
                        onClick={(e) => {
                          e.stopPropagation();
                          convAction.mutate({ id: conv.id, action: "pause" });
                        }}
                        className="inline-flex items-center gap-1 rounded border border-amber-500/40 px-2 py-0.5 text-[10px] text-amber-200"
                      >
                        <Pause className="h-3 w-3" /> Pause
                      </span>
                    )}
                    {conv.conversation_status === "paused" &&
                      hasPermission("conversations.resume") && (
                        <span
                          role="button"
                          tabIndex={0}
                          onClick={(e) => {
                            e.stopPropagation();
                            convAction.mutate({ id: conv.id, action: "resume" });
                          }}
                          className="inline-flex items-center gap-1 rounded border border-emerald-500/40 px-2 py-0.5 text-[10px] text-emerald-200"
                        >
                          <Play className="h-3 w-3" /> Resume
                        </span>
                      )}
                    {conv.conversation_status !== "closed" &&
                      conv.conversation_status !== "archived" &&
                      hasPermission("conversations.stop") && (
                        <span
                          role="button"
                          tabIndex={0}
                          onClick={(e) => {
                            e.stopPropagation();
                            convAction.mutate({ id: conv.id, action: "stop" });
                          }}
                          className="inline-flex items-center gap-1 rounded border border-rose-500/40 px-2 py-0.5 text-[10px] text-rose-200"
                        >
                          <Square className="h-3 w-3" /> Stop
                        </span>
                      )}
                  </div>
                </button>
              ))}
              {convsQuery.data?.items.length === 0 && (
                <p className="text-xs text-slate-500">No conversations linked to this case.</p>
              )}
            </div>
          </SurfaceCard>

          <SurfaceCard title="Message Timeline" className="lg:col-span-2">
            {!selectedConversationId ? (
              <p className="text-xs text-slate-500">Select a conversation to view messages.</p>
            ) : (
              <div className="space-y-2">
                {messagesQuery.data?.items.map((msg) => (
                  <div
                    key={msg.id}
                    className="rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs"
                  >
                    <div className="flex items-center justify-between text-[11px] text-slate-400">
                      <span className="font-mono">{msg.sender_type}</span>
                      <span className="font-mono">
                        {new Date(msg.sent_at).toLocaleString()}
                      </span>
                    </div>
                    <p className="mt-1.5 text-slate-200">{msg.message_content}</p>
                    <p className="mt-1 font-mono text-[10px] text-slate-500">
                      ext_id: {msg.external_message_id}
                    </p>
                  </div>
                ))}
              </div>
            )}
          </SurfaceCard>
        </div>
      )}

      {tab === "evidence" && (
        <div className="space-y-4">
          <SurfaceCard
            title="Evidence Vault"
            subtitle="SHA-256 verified storage (opaque keys; paths never exposed)"
            action={
              hasPermission("evidence.create") && (
                <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg bg-cyan-500 px-3 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400">
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  Upload Evidence
                  <input
                    type="file"
                    aria-label="Upload evidence file"
                    className="hidden"
                    onChange={handleFileUpload}
                  />
                </label>
              )
            }
          >
            {uploadError && <ErrorBanner title="Upload rejected" message={uploadError} />}
            <div className="space-y-2">
              {evidenceQuery.data?.items.map((item) => (
                <div
                  key={item.id}
                  onClick={() => setSelectedEvidence(item)}
                  className="flex cursor-pointer flex-col gap-2 rounded-lg border border-slate-800 bg-slate-950/70 p-3 text-xs sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-medium text-slate-100">{item.file_name}</span>
                      <StatusBadge tone={INTEGRITY_TONE[item.integrity_status] ?? "slate"}>
                        {item.integrity_status.toUpperCase()}
                      </StatusBadge>
                    </div>
                    <p className="mt-1 font-mono text-[11px] text-slate-400">
                      SHA-256: {item.sha256_hash}
                    </p>
                  </div>
                  <div className="flex shrink-0 gap-2">
                    {hasPermission("evidence.verify") && (
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation();
                          setSelectedEvidence(item);
                          verifyMutation.mutate(item.id);
                        }}
                        className="inline-flex items-center gap-1 rounded border border-emerald-500/40 px-2.5 py-1 text-[11px] text-emerald-200"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" /> Verify
                      </button>
                    )}
                    <button
                      type="button"
                      onClick={(e) => {
                        e.stopPropagation();
                        evidenceApi.download(item.id, item.file_name, accessToken);
                      }}
                      className="inline-flex items-center gap-1 rounded border border-slate-700 px-2.5 py-1 text-[11px] text-slate-200"
                    >
                      <Download className="h-3.5 w-3.5" /> Download
                    </button>
                  </div>
                </div>
              ))}
              {evidenceQuery.data?.items.length === 0 && (
                <p className="text-xs text-slate-500">No evidence uploaded for this case.</p>
              )}
            </div>
          </SurfaceCard>

          {selectedEvidence && (
            <SurfaceCard
              title={`Verification History — ${selectedEvidence.file_name}`}
              subtitle="Immutable SHA-256 comparison records"
            >
              <div className="space-y-2 text-xs">
                {verificationsQuery.data?.map((v) => (
                  <div
                    key={v.id}
                    className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 p-2.5"
                  >
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="h-3.5 w-3.5 text-emerald-400" />
                      <StatusBadge tone={v.verification_result === "match" ? "emerald" : "rose"}>
                        {v.verification_result.toUpperCase()}
                      </StatusBadge>
                    </div>
                    <span className="font-mono text-[11px] text-slate-400">
                      {new Date(v.verified_at).toLocaleString()}
                    </span>
                  </div>
                ))}
                {verificationsQuery.data?.length === 0 && (
                  <p className="text-slate-500">No verification runs recorded yet.</p>
                )}
              </div>
            </SurfaceCard>
          )}
        </div>
      )}

      {tab === "activity" && (
        <SurfaceCard title="Operational Activity Timeline">
          <div className="space-y-2 text-xs">
            {activityQuery.data?.items.map((act) => (
              <div
                key={act.id}
                className="flex items-center justify-between rounded border border-slate-800 bg-slate-950/60 p-3"
              >
                <div>
                  <span className="font-mono text-cyan-300">{act.activity_type}</span>
                  <p className="mt-0.5 text-slate-300">{act.description}</p>
                </div>
                <span className="font-mono text-[11px] text-slate-500">
                  {new Date(act.created_at).toLocaleString()}
                </span>
              </div>
            ))}
          </div>
        </SurfaceCard>
      )}
    </div>
  );
}
