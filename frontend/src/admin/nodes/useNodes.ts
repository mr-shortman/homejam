/** The nodes, for admins only. Events tell that something changed, but not how far a backup is. */
import { useQuery } from "@tanstack/react-query";
import { useMe } from "../../auth/useMe";
import { api } from "../../lib/api";
import type { BackupNode, BackupNodes } from "../../lib/types";

export const NODES_KEY = ["nodes", "list"];
const RUNNING_MS = 2000;
/** Problems like a node that is gone come with the time and not with an event. */
const IDLE_MS = 5 * 60_000;

/** `live`: for the page that shows how far a backup is. One that waits for its node needs no hurry. */
export function useNodes({ live = false } = {}) {
  const isAdmin = useMe().data?.role === "admin";
  const query = useQuery({
    queryKey: NODES_KEY,
    queryFn: () => api.get<BackupNodes>("/api/nodes"),
    enabled: isAdmin,
    refetchInterval: ({ state }) =>
      live && state.data?.nodes.some((node) => node.current !== null || (node.queued && node.online))
        ? RUNNING_MS
        : IDLE_MS,
  });
  // Somebody who is no longer an admin may still have the last answer.
  return { data: isAdmin ? query.data : undefined, error: isAdmin ? query.error : null };
}

/** What an admin should look at. Empty for everybody else. */
export function useTroubledNodes(): BackupNode[] {
  return (useNodes().data?.nodes ?? []).filter((node) => node.problems.length > 0);
}
