import { apiRequest } from "@/lib/api-client";

export interface WebsiteAdapterStatus {
  adapter_id: string;
  target_domain: string;
  available: boolean;
  status: string;
  detail: string;
}

export interface WebsiteAdaptersStatusPayload {
  playwright: {
    engine: string;
    installed: boolean;
    status: string;
    install_hint: string | null;
  };
  adapters: WebsiteAdapterStatus[];
}

export const websitesApi = {
  getAdaptersStatus() {
    return apiRequest<WebsiteAdaptersStatusPayload>("/website-adapters/status");
  },
  listAdapters() {
    return apiRequest<
      Array<{
        adapter_id: string;
        display_name: string;
        target_domain: string;
        layout_description: string;
        available: boolean;
      }>
    >("/website-adapters");
  },
};
