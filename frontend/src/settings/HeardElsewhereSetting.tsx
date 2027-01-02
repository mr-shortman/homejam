/** Deletes what the server knows from imported histories. Not there without one. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { HeardElsewhere } from "../lib/types";
import { Button } from "../ui/Button";
import { ConfirmDialog } from "../ui/Dialog";
import { useToast } from "../ui/Toast";

const messages = defineMessages({
  en: {
    title: "Heard in other apps",
    hint: "{songs} songs with {plays} plays from histories you imported. They shape your mixes and suggestions. Nobody else can see that, not even admins.",
    delete: "Delete",
    confirmTitle: "Delete what you heard in other apps?",
    confirmMessage: "Your mixes and suggestions then only follow from what you hear here. The plays of songs in your library stay.",
    done: "Deleted. Your mixes are made anew.",
  },
  de: {
    title: "In anderen Apps gehört",
    hint: "{songs} Songs mit {plays} Wiedergaben aus importierten Hörverläufen. Danach richten sich deine Mixe und Vorschläge. Das sieht sonst niemand, auch kein Admin.",
    delete: "Löschen",
    confirmTitle: "Löschen, was du in anderen Apps gehört hast?",
    confirmMessage: "Deine Mixe und Vorschläge richten sich dann nur noch nach dem, was du hier hörst. Die Wiedergaben von Songs in deiner Bibliothek bleiben.",
    done: "Gelöscht. Deine Mixe werden neu gemacht.",
  },
});

export function HeardElsewhereSetting() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const toast = useToast((state) => state.show);
  const queryClient = useQueryClient();
  const [open, setOpen] = useState(false);
  const heard = useQuery({
    queryKey: ["explore", "heard"],
    queryFn: () => api.get<HeardElsewhere>("/api/explore/heard"),
  });
  const forget = useMutation({
    mutationFn: () => api.delete<void>("/api/explore/heard"),
    onSuccess: () => {
      toast(t("done"));
      void queryClient.invalidateQueries({ queryKey: ["explore"] });
    },
    onError: (error) => toast(errorMessage(error, locale)),
  });
  if (!heard.data || heard.data.songs === 0) return null;
  const { songs, plays } = heard.data;

  return (
    <section className="flex items-center justify-between gap-6">
      <span>
        <span className="block font-semibold">{t("title")}</span>
        <span className="mt-0.5 block text-sm text-text-muted">
          {t("hint", { songs: songs.toLocaleString(locale), plays: plays.toLocaleString(locale) })}
        </span>
      </span>
      <Button disabled={forget.isPending} onClick={() => setOpen(true)}>
        {t("delete")}
      </Button>
      <ConfirmDialog
        open={open}
        title={t("confirmTitle")}
        message={t("confirmMessage")}
        confirmLabel={t("delete")}
        danger
        onConfirm={() => forget.mutate()}
        onClose={() => setOpen(false)}
      />
    </section>
  );
}
