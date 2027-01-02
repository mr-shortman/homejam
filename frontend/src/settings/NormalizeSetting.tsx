/** Settings → Playback: all tracks equally loud. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Me } from "../lib/types";
import { SwitchRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    title: "Normalize volume",
    hint: "Louder tracks are turned down. Has no effect on iPhone/iPad.",
  },
  de: {
    title: "Lautstärke normalisieren",
    hint: "Lautere Titel werden leiser gestellt. Hat auf iPhone/iPad keine Wirkung.",
  },
});

export function NormalizeSetting({ user }: { user: Me }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const change = useMutation({
    mutationFn: (value: boolean) => api.patch<Me>("/api/me", { normalize_volume: value }),
    onSuccess: (me) => queryClient.setQueryData(["me"], me),
  });

  return (
    <SwitchRow
      title={t("title")}
      hint={t("hint")}
      checked={change.isPending ? change.variables : user.normalize_volume}
      onChange={(value) => change.mutate(value)}
      error={change.isError ? errorMessage(change.error, locale) : null}
    />
  );
}
