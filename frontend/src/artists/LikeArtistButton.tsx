/** Heart of an artist: new releases are looked up every day and imported. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Heart } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { useConnection } from "../lib/connection";
import type { Artist, ArtistDetail } from "../lib/types";
import { IconButton } from "../ui/Button";
import { useToast } from "../ui/Toast";

const messages = defineMessages({
  en: {
    like: "Like artist",
    unlike: "Unlike artist",
    liked: "New releases of {name} will be downloaded",
  },
  de: {
    like: "Künstler liken",
    unlike: "Künstler nicht mehr liken",
    liked: "Neue Veröffentlichungen von {name} werden heruntergeladen",
  },
});

export function LikeArtistButton({ artist }: { artist: Artist }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const online = useConnection((state) => state.online);
  const show = useToast((state) => state.show);
  const queryClient = useQueryClient();

  function setFavorite(favorite: boolean) {
    queryClient.setQueryData<ArtistDetail>(["artist", artist.id], (current) => current && { ...current, favorite });
  }

  const change = useMutation({
    mutationFn: (favorite: boolean) =>
      favorite ? api.put<void>(`/api/artists/${artist.id}/favorite`) : api.delete<void>(`/api/artists/${artist.id}/favorite`),
    onMutate: setFavorite,
    onSuccess: (_data, favorite) => {
      if (favorite) show(t("liked", { name: artist.name }));
    },
    onError: (error, favorite) => {
      setFavorite(!favorite);
      show(errorMessage(error, locale));
    },
    onSettled: () => {
      for (const queryKey of [["artists"], ["artist"], ["home"]]) void queryClient.invalidateQueries({ queryKey });
    },
  });

  return (
    <IconButton
      variant="tonal"
      label={t(artist.favorite ? "unlike" : "like")}
      aria-pressed={artist.favorite}
      className={artist.favorite ? "text-accent" : ""}
      disabled={change.isPending || !online}
      onClick={() => change.mutate(!artist.favorite)}
    >
      <Heart size={20} fill={artist.favorite ? "currentColor" : "none"} aria-hidden="true" />
    </IconButton>
  );
}
