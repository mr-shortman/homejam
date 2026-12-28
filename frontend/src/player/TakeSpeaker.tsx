/** A speaker that plays for somebody else is only taken after a question. */
import { useState, type ReactNode } from "react";
import { defineMessages, useT } from "../i18n";
import { ApiError } from "../lib/api";
import type { SpeakerUse } from "../lib/types";
import { ConfirmDialog } from "../ui/Dialog";

const messages = defineMessages({
  en: {
    title: "Take over the speaker?",
    use: "{user} is listening on {name} right now.",
    consequence: "The music there stops or goes on without this speaker.",
    confirm: "Take over",
  },
  de: {
    title: "Lautsprecher übernehmen?",
    use: "{user} hört gerade auf {name}.",
    consequence: "Die Musik dort hält an oder spielt ohne diesen Lautsprecher weiter.",
    confirm: "Übernehmen",
  },
});

type Request = (take: boolean) => Promise<void>;

/** `ask` sends the request without `take` and, when somebody uses the speaker, again after a yes. */
export function useTakeSpeaker(onError: (error: unknown) => void): { ask: (request: Request) => void; dialog: ReactNode } {
  const t = useT(messages);
  const [open, setOpen] = useState<{ speakers: SpeakerUse[]; request: Request } | null>(null);

  function ask(request: Request) {
    request(false).catch((error: unknown) => {
      if (error instanceof ApiError && error.code === "speaker_in_use") {
        setOpen({ speakers: (error.details.speakers as SpeakerUse[] | undefined) ?? [], request });
      } else {
        onError(error);
      }
    });
  }

  const dialog = (
    <ConfirmDialog
      open={open !== null}
      title={t("title")}
      message={
        <>
          {open?.speakers.map((use) => (
            <p key={`${use.name} ${use.user}`}>{t("use", { user: use.user, name: use.name })}</p>
          ))}
          <p className="mt-2">{t("consequence")}</p>
        </>
      }
      confirmLabel={t("confirm")}
      onConfirm={() => open?.request(true).catch(onError)}
      onClose={() => setOpen(null)}
    />
  );
  return { ask, dialog };
}
