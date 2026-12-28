import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import type { AuditLogItem, PaginatedData } from "@/types/api";

export function useAuditLogs(page: number, pageSize = 20) {
  return useQuery({
    queryKey: ["audit-logs", page, pageSize],
    queryFn: async () => {
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(pageSize),
      });
      const res = await apiRequest<PaginatedData<AuditLogItem>>(
        `/audit-logs?${params.toString()}`,
      );
      return res.data;
    },
    retry: false,
  });
}
