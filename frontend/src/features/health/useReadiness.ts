import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import type { ReadinessStatus } from "@/types/api";

export function useReadiness() {
  return useQuery({
    queryKey: ["health", "ready"],
    queryFn: async () => {
      const res = await apiRequest<ReadinessStatus>("/health/ready", { skipAuth: true });
      return res.data;
    },
    refetchInterval: 30_000,
    retry: 1,
  });
}
