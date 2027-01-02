/** Whether the radios stand among the playlists. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { Me } from "../lib/types";
import { SwitchRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    title: "Show radios among the playlists",
    hint: "Every radio you start stays there until you hide it, up to ten.",
  },
  de: {
    title: "Radios bei den Playlists anzeigen",
    hint: "Jedes Radio, das du startest, bleibt dort, bis du es ausblendest, höchstens zehn.",
  },
});

export function RadioListSetting({ user }: { user: Me }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const change = useMutation({
    mutationFn: (value: boolean) => api.patch<Me>("/api/me", { show_radios: value }),
    onSuccess: (me) => queryClient.setQueryData(["me"], me),
  });

  return (
    <SwitchRow
      title={t("title")}
      hint={t("hint")}
      checked={change.isPending ? change.variables : user.show_radios}
      onChange={(value) => change.mutate(value)}
      error={change.isError ? errorMessage(change.error, locale) : null}
    />
  );
}
