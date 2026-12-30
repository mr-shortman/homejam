/** Whether lossless songs are converted to AAC in advance, or when a device needs them. */
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatBytes } from "../lib/format";
import type { MusicCopies } from "../lib/types";

const messages = defineMessages({
  en: {
    title: "Convert all songs in advance",
    ahead: "Every lossless song also gets an AAC file, about {size} for all of them. Offline downloads, parties and speakers never wait for it.",
    onDemand:
      "Lossless songs are only converted to AAC when a device needs it, for example for offline, parties and speakers. That takes a few seconds the first time. The server keeps about {limit} of these files; all of them would need {size}.",
  },
  de: {
    title: "Alle Songs im Voraus umwandeln",
    ahead: "Jeder verlustfreie Song bekommt zusätzlich eine AAC-Datei, für alle zusammen etwa {size}. Offline-Downloads, Partys und Lautsprecher warten dann nie darauf.",
    onDemand:
      "Verlustfreie Songs werden erst in AAC umgewandelt, wenn ein Gerät das braucht, zum Beispiel für Offline, Partys und Lautsprecher. Das dauert beim ersten Mal ein paar Sekunden. Der Server behält etwa {limit} dieser Dateien; alle zusammen bräuchten {size}.",
  },
});

const URL = "/api/admin/music-folders/copies";
const KEY = ["music-folders", "copies"];

export function MusicCopiesSetting() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const copies = useQuery({ queryKey: KEY, queryFn: () => api.get<MusicCopies>(URL) });
  const change = useMutation({
    mutationFn: (ahead: boolean) => api.put<MusicCopies>(URL, { ahead }),
    onSuccess: (state) => queryClient.setQueryData(KEY, state),
  });
  const error = change.error ?? copies.error;
  // Without lossless songs there is nothing to choose.
  const isShown = copies.data !== undefined && (copies.data.ahead || copies.data.all_bytes > 0);
  const ahead = change.isPending ? change.variables : copies.data?.ahead;

  return (
    <div className="space-y-2">
      {isShown && (
        <label className="flex items-center justify-between gap-6">
          <span>
            <span className="block text-sm font-medium">{t("title")}</span>
            <span className="mt-0.5 block text-sm text-text-muted">
              {t(ahead ? "ahead" : "onDemand", {
                size: formatBytes(copies.data.all_bytes),
                limit: formatBytes(copies.data.limit_bytes),
              })}
            </span>
          </span>
          <input
            type="checkbox"
            className="switch"
            aria-label={t("title")}
            checked={ahead ?? false}
            disabled={change.isPending}
            onChange={(event) => change.mutate(event.target.checked)}
          />
        </label>
      )}
      {error && (
        <p className="text-sm text-danger" role="alert">
          {errorMessage(error, locale)}
        </p>
      )}
    </div>
  );
}
