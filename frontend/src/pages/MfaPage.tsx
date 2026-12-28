import { useState, type FormEvent } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ShieldCheck, ShieldOff } from "lucide-react";
import { ErrorBanner } from "@/components/feedback/ErrorBanner";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { SurfaceCard } from "@/components/ui/SurfaceCard";
import { mfaApi, type MFAEnrollData } from "@/features/auth/mfaApi";
import { ApiClientError } from "@/lib/api-client";

export function MfaPage() {
  const queryClient = useQueryClient();
  const [enrollment, setEnrollment] = useState<MFAEnrollData | null>(null);
  const [verifyCode, setVerifyCode] = useState("");
  const [disablePassword, setDisablePassword] = useState("");
  const [disableCode, setDisableCode] = useState("");
  const [error, setError] = useState<string | null>(null);

  const statusQuery = useQuery({
    queryKey: ["auth", "mfa", "status"],
    queryFn: async () => (await mfaApi.status()).data,
  });

  const enrollMutation = useMutation({
    mutationFn: async () => (await mfaApi.enroll()).data,
    onSuccess: (data) => {
      setEnrollment(data);
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["auth", "mfa", "status"] });
    },
    onError: (err) => {
      setError(err instanceof ApiClientError ? err.message : "Failed to enroll MFA.");
    },
  });

  const verifyMutation = useMutation({
    mutationFn: () => mfaApi.verify(verifyCode.trim()),
    onSuccess: () => {
      setVerifyCode("");
      setEnrollment(null); // Clear sensitive enrollment secret & recovery codes from memory!
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["auth", "mfa", "status"] });
    },
    onError: (err) => {
      setError(err instanceof ApiClientError ? err.message : "Verification failed.");
    },
  });

  const disableMutation = useMutation({
    mutationFn: () => mfaApi.disable(disablePassword, disableCode.trim()),
    onSuccess: () => {
      setDisablePassword("");
      setDisableCode("");
      setError(null);
      queryClient.invalidateQueries({ queryKey: ["auth", "mfa", "status"] });
    },
    onError: (err) => {
      setError(err instanceof ApiClientError ? err.message : "Failed to disable MFA.");
    },
  });

  const handleVerify = (e: FormEvent) => {
    e.preventDefault();
    verifyMutation.mutate();
  };

  const handleDisable = (e: FormEvent) => {
    e.preventDefault();
    disableMutation.mutate();
  };

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <div>
        <p className="font-mono text-xs uppercase tracking-wider text-cyan-400">
          Account Security
        </p>
        <h1 className="mt-1 text-2xl font-semibold text-white">Multi-Factor Authentication</h1>
        <p className="mt-1 text-sm text-slate-400">
          RFC 6238 TOTP protection with encrypted secrets and single-use hashed recovery codes.
        </p>
      </div>

      {error && <ErrorBanner title="MFA Error" message={error} />}

      <SurfaceCard title="Current MFA Status">
        {statusQuery.isLoading && <p className="text-xs text-slate-400">Loading MFA status...</p>}
        {statusQuery.data && (
          <div className="flex flex-wrap items-center justify-between gap-4 text-xs">
            <div className="space-y-1">
              <StatusBadge tone={statusQuery.data.is_enabled ? "emerald" : "amber"}>
                {statusQuery.data.is_enabled ? "ENABLED" : "NOT ENABLED"}
              </StatusBadge>
              <p className="text-slate-400">
                Remaining recovery codes: {statusQuery.data.remaining_recovery_codes}
              </p>
            </div>
            {!statusQuery.data.is_enabled && !enrollment && (
              <button
                type="button"
                disabled={enrollMutation.isPending}
                onClick={() => enrollMutation.mutate()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400"
              >
                <ShieldCheck className="h-4 w-4" /> Enable TOTP MFA
              </button>
            )}
          </div>
        )}
      </SurfaceCard>

      {enrollment && (
        <SurfaceCard
          title="Complete MFA Enrollment"
          subtitle="Save these recovery codes NOW — they are never shown again."
        >
          <div className="space-y-4 text-xs">
            <div className="rounded-lg border border-slate-800 bg-slate-950 p-3">
              <p className="text-slate-400">Setup Key (Base32)</p>
              <p className="mt-1 break-all font-mono text-sm text-cyan-300">{enrollment.secret}</p>
              <p className="mt-2 break-all font-mono text-[10px] text-slate-500">
                {enrollment.otpauth_uri}
              </p>
            </div>
            <div className="rounded-lg border border-amber-500/30 bg-amber-950/20 p-3">
              <p className="font-medium text-amber-200">Single-Use Recovery Codes</p>
              <div className="mt-2 grid grid-cols-2 gap-1.5 font-mono text-amber-100">
                {enrollment.recovery_codes.map((code) => (
                  <span key={code}>{code}</span>
                ))}
              </div>
            </div>
            <form onSubmit={handleVerify} className="flex gap-2">
              <input
                aria-label="6-digit TOTP verification code"
                value={verifyCode}
                onChange={(e) => setVerifyCode(e.target.value)}
                placeholder="123456"
                className="flex-1 rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-xs text-slate-100"
              />
              <button
                type="submit"
                disabled={verifyMutation.isPending || verifyCode.trim().length < 6}
                className="rounded-lg bg-emerald-500 px-4 py-2 text-xs font-semibold text-slate-950 disabled:opacity-50"
              >
                Verify & Activate
              </button>
            </form>
          </div>
        </SurfaceCard>
      )}

      {statusQuery.data?.is_enabled && (
        <SurfaceCard title="Disable MFA" subtitle="Requires current password and valid TOTP code">
          <form onSubmit={handleDisable} className="space-y-3 text-xs">
            <input
              type="password"
              aria-label="Current password"
              value={disablePassword}
              onChange={(e) => setDisablePassword(e.target.value)}
              placeholder="Current password"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 text-slate-100"
            />
            <input
              aria-label="Current TOTP code"
              value={disableCode}
              onChange={(e) => setDisableCode(e.target.value)}
              placeholder="6-digit TOTP code"
              className="w-full rounded-lg border border-slate-700 bg-slate-950 px-3 py-2 font-mono text-slate-100"
            />
            <button
              type="submit"
              disabled={disableMutation.isPending || !disablePassword || !disableCode}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 bg-rose-500/10 px-3.5 py-2 font-medium text-rose-200 disabled:opacity-50"
            >
              <ShieldOff className="h-4 w-4" /> Disable MFA
            </button>
          </form>
        </SurfaceCard>
      )}
    </div>
  );
}
