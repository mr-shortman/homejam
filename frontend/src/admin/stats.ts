/** The numbers of the server. Several pages of the admin area show a part of them. */
import { useQuery } from "@tanstack/react-query";
import { api } from "../lib/api";
import type { AdminStats, Invite, MusicFolder } from "../lib/types";

/** How soon to ask again while the server measures its folders. */
const REFRESH_MS = 2000;

export function useStats() {
  return useQuery({
    queryKey: ["admin", "stats"],
    queryFn: () => api.get<AdminStats>("/api/admin/stats"),
    refetchInterval: (query) => (query.state.data?.storage.measuring ? REFRESH_MS : false),
  });
}

export function useInvites() {
  return useQuery({ queryKey: ["admin", "invites"], queryFn: () => api.get<Invite[]>("/api/invites") });
}

export const FOLDERS_URL = "/api/admin/music-folders";
export const FOLDERS_KEY = ["music-folders"];
/** The number of songs grows while a folder is read; only its beginning and end are sent as events. */
const SCAN_MS = 5000;

export function useMusicFolders() {
  return useQuery({
    queryKey: FOLDERS_KEY,
    queryFn: () => api.get<MusicFolder[]>(FOLDERS_URL),
    refetchInterval: (query) => (query.state.data?.some((folder) => folder.scanning) ? SCAN_MS : false),
  });
}
