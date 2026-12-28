/** The nodes, for admins only. Events tell that something changed, but not how far a backup is. */
import { useQuery } from "@tanstack/react-query";
import { useMe } from "../../auth/useMe";
import { api } from "../../lib/api";
import type { BackupNode, BackupNodes } from "../../lib/types";

export const NODES_KEY = ["nodes", "list"];
const RUNNING_MS = 2000;
/** Problems like a node that is gone come with the time and not with an event. */
const IDLE_MS = 5 * 60_000;

export function useNodes({ live = false } = {}) {
  const isAdmin = useMe().data?.role === "admin";
  return useQuery({
    queryKey: NODES_KEY,
    queryFn: () => api.get<BackupNodes>("/api/nodes"),
    enabled: isAdmin,
    refetchInterval: (query) =>
      live && query.state.data?.nodes.some((node) => node.current !== null || node.queued) ? RUNNING_MS : IDLE_MS,
  });
}

/** What an admin should look at. Empty for everybody else. */
export function useTroubledNodes(): BackupNode[] {
  return (useNodes().data?.nodes ?? []).filter((node) => node.problems.length > 0);
}
