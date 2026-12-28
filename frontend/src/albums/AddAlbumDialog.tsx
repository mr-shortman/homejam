/** Adds all songs of an album to a playlist: one click on the playlist, or on a new one. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ListMusic, Plus } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { AlbumDetail, Playlist } from "../lib/types";
import { usePlayer } from "../player/store";
import { useCreatePlaylist } from "../tracks/mutations";
import { Button } from "../ui/Button";
import { Dialog } from "../ui/Dialog";
import { Spinner } from "../ui/Spinner";
import { useToast } from "../ui/Toast";

const messages = defineMessages({
  en: {
    heading: "Add to playlist",
    hint: "Which playlist should get all songs of “{title}”?",
    trackCount: "{count} tracks",
    empty: "No playlists yet.",
    newPlaylist: "New playlist",
    create: "Create and add",
    cancel: "Cancel",
    added: "{added} tracks added to “{playlist}”",
    some: "{added} tracks added to “{playlist}”, {skipped} were already there",
    none: "All songs are already in “{playlist}”",
  },
  de: {
    heading: "Zu Playlist hinzufügen",
    hint: "Welche Playlist soll alle Titel von „{title}“ bekommen?",
    trackCount: "{count} Titel",
    empty: "Noch keine Playlists.",
    newPlaylist: "Neue Playlist",
    create: "Erstellen und hinzufügen",
    cancel: "Abbrechen",
    added: "{added} Titel zu „{playlist}“ hinzugefügt",
    some: "{added} Titel zu „{playlist}“ hinzugefügt, {skipped} waren schon da",
    none: "Alle Titel sind schon in „{playlist}“",
  },
});

interface AddAlbumDialogProps {
  onClose: () => void;
  album: AlbumDetail;
}

/** Mounted only while it is open. */
export function AddAlbumDialog({ onClose, album }: AddAlbumDialogProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const create = useCreatePlaylist();
  const [newName, setNewName] = useState(album.title.slice(0, 100));

  const query = useQuery({
    queryKey: ["playlists", "library"],
    queryFn: () => api.get<Playlist[]>("/api/playlists?scope=library"),
  });
  const playlists = query.data?.filter((playlist) => playlist.can_add);

  const add = useMutation({
    mutationFn: async (target: Playlist | string) => {
      const playlist = typeof target === "string" ? await create.mutateAsync(target) : target;
      const ids = album.tracks.map((track) => track.id);
      // All in one request: they get the same date, so sorting by it keeps the order of the album.
      const result = await api.post<{ added: number; skipped: number }>(`/api/playlists/${playlist.id}/tracks`, {
        track_ids: ids,
      });
      return { ...result, playlist, ids };
    },
    onSuccess: ({ added, skipped, playlist, ids }) => {
      for (const id of ids) usePlayer.getState().acceptSuggestion(id, { type: "playlist", id: playlist.id });
      const text = added === 0 ? "none" : skipped === 0 ? "added" : "some";
      useToast.getState().show(t(text, { added, skipped, playlist: playlist.name }));
      onClose();
    },
    onSettled: () => {
      for (const queryKey of [["playlist"], ["playlists"], ["home"]]) void queryClient.invalidateQueries({ queryKey });
    },
  });
  const error = query.error ?? add.error;

  return (
    <Dialog
      open
      onClose={onClose}
      title={t("heading")}
      footer={
        <Button variant="ghost" onClick={onClose}>
          {t("cancel")}
        </Button>
      }
    >
      <div className="space-y-4">
        <p className="text-sm wrap-anywhere text-text-muted">{t("hint", { title: album.title })}</p>
        {query.isPending && <Spinner className="h-5 w-5" />}
        {playlists?.length === 0 && <p className="text-sm text-text-muted">{t("empty")}</p>}
        {playlists !== undefined && playlists.length > 0 && (
          <ul className="-mx-3 max-h-72 overflow-y-auto">
            {playlists.map((playlist) => (
              <li key={playlist.id}>
                <button
                  type="button"
                  className="flex min-h-11 w-full items-center gap-3 rounded-2xl px-3 py-1.5 text-left hover:bg-surface-raised disabled:opacity-60"
                  disabled={add.isPending}
                  onClick={() => add.mutate(playlist)}
                >
                  <ListMusic size={20} className="shrink-0" aria-hidden="true" />
                  <span className="min-w-0 flex-1 truncate font-medium">{playlist.name}</span>
                  <span className="shrink-0 text-xs text-text-muted">
                    {t("trackCount", { count: playlist.track_count })}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        <form
          onSubmit={(event) => {
            event.preventDefault();
            if (newName.trim() !== "" && !add.isPending) add.mutate(newName.trim());
          }}
        >
          <label className="block text-sm text-text-muted" htmlFor="album-playlist-name">
            {t("newPlaylist")}
          </label>
          <div className="mt-1 flex flex-wrap items-center gap-2">
            <input
              id="album-playlist-name"
              className="field min-w-40 flex-1"
              maxLength={100}
              value={newName}
              onChange={(event) => setNewName(event.target.value)}
            />
            <Button type="submit" disabled={newName.trim() === "" || add.isPending}>
              <Plus size={18} aria-hidden="true" />
              {t("create")}
            </Button>
          </div>
        </form>
        {error !== null && (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(error, locale)}
          </p>
        )}
      </div>
    </Dialog>
  );
}
