/** What the card and the page of a list share. */
import { queryOptions } from "@tanstack/react-query";
import { useT } from "../i18n";
import { api } from "../lib/api";
import type { ExploreList, ExploreListPage } from "../lib/types";
import { messages } from "./messages";

const STALE_MS = 10 * 60_000;
const WEEK_MS = 7 * 24 * 60 * 60_000;

export function listQuery(id: string | number) {
  return queryOptions({
    queryKey: ["explore", "list", String(id)],
    queryFn: () => api.get<ExploreListPage>(`/api/explore/lists/${encodeURIComponent(id)}`),
    staleTime: STALE_MS,
  });
}

/** The days of the server are those of UTC. */
export function useListTitle({ kind, number, day }: ExploreList): string {
  const t = useT(messages);
  if (kind === "day") return t("dayMix", { number });
  return t(Date.now() - Date.parse(day) < WEEK_MS ? "week" : "lastWeek");
}
