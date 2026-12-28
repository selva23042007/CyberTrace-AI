import { useQuery } from "@tanstack/react-query";
import { apiRequest } from "@/lib/api-client";
import type { ModuleItem } from "@/types/api";

export function useModules(enabled = true) {
  return useQuery({
    queryKey: ["system", "modules"],
    queryFn: async () => {
      const res = await apiRequest<ModuleItem[]>("/system/modules");
      return res.data;
    },
    enabled,
  });
}
