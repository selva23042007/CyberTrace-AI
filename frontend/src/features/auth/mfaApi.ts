import { apiRequest } from "@/lib/api-client";

export interface MFAStatus {
  is_enabled: boolean;
  enrolled_at: string | null;
  verified_at: string | null;
  remaining_recovery_codes: number;
}

export interface MFAEnrollData {
  secret: string;
  otpauth_uri: string;
  recovery_codes: string[];
}

export const mfaApi = {
  status: () => apiRequest<MFAStatus>("/auth/mfa/status"),

  enroll: () => apiRequest<MFAEnrollData>("/auth/mfa/enroll", { method: "POST" }),

  verify: (totpCode: string) =>
    apiRequest<{ status: string }>("/auth/mfa/verify", {
      method: "POST",
      body: { totp_code: totpCode },
    }),

  disable: (currentPassword: string, totpCode?: string, recoveryCode?: string) =>
    apiRequest<{ status: string }>("/auth/mfa/disable", {
      method: "POST",
      body: {
        current_password: currentPassword,
        totp_code: totpCode || null,
        recovery_code: recoveryCode || null,
      },
    }),
};
