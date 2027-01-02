/** Admin cookies.txt: status, upload and removal. */
import { useRef } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Trash2, Upload } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { AdminStats } from "../lib/types";
import { Button } from "../ui/Button";
import { SettingGroup, SettingRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    heading: "Cookies",
    hint: "A cookies.txt helps with age-restricted videos and with YouTube's bot check.",
    present: "cookies.txt is uploaded.",
    absent: "No cookies.txt uploaded.",
    uploadedAt: "Uploaded {when}",
    upload: "Upload cookies.txt",
    remove: "Remove cookies.txt",
  },
  de: {
    heading: "Cookies",
    hint: "Eine cookies.txt hilft bei Videos mit Altersbeschränkung und bei der Bot-Prüfung von YouTube.",
    present: "cookies.txt ist hochgeladen.",
    absent: "Keine cookies.txt hochgeladen.",
    uploadedAt: "Hochgeladen {when}",
    upload: "cookies.txt hochladen",
    remove: "cookies.txt entfernen",
  },
});

interface CookiesSectionProps {
  cookies: AdminStats["cookies"];
}

export function CookiesSection({ cookies }: CookiesSectionProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const fileInput = useRef<HTMLInputElement>(null);

  const upload = useMutation({
    mutationFn: (file: File) => {
      const form = new FormData();
      form.append("file", file);
      return api.put<void>("/api/admin/cookies", form);
    },
    // The same file can be chosen again, also after an error.
    onSettled: () => {
      if (fileInput.current) fileInput.current.value = "";
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
    },
  });

  const remove = useMutation({
    mutationFn: () => api.delete<void>("/api/admin/cookies"),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
    },
  });

  return (
    <SettingGroup>
      <SettingRow
        title={t("heading")}
        hint={t("hint")}
        error={upload.isError || remove.isError ? errorMessage(upload.error ?? remove.error, locale) : null}
        below={
          <div className="space-y-3">
            <p className="text-sm">
              {cookies.present ? t("present") : t("absent")}
              {cookies.present && cookies.uploaded_at !== null && (
                <span className="text-text-muted"> · {t("uploadedAt", { when: formatDateTime(cookies.uploaded_at, locale) })}</span>
              )}
            </p>
            <input
              ref={fileInput}
              type="file"
              accept=".txt,text/plain"
              hidden
              onChange={(event) => {
                const file = event.target.files?.[0];
                if (file) upload.mutate(file);
              }}
            />
            <div className="flex flex-wrap gap-2">
              <Button disabled={upload.isPending} onClick={() => fileInput.current?.click()}>
                <Upload size={16} aria-hidden="true" />
                {t("upload")}
              </Button>
              {cookies.present && (
                <Button disabled={remove.isPending} onClick={() => remove.mutate()}>
                  <Trash2 size={16} aria-hidden="true" />
                  {t("remove")}
                </Button>
              )}
            </div>
          </div>
        }
      />
    </SettingGroup>
  );
}
