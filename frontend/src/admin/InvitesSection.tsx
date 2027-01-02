/** Admin invites: create, copy the link, list open invites and revoke. */
import { useState } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { Plus, X } from "lucide-react";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { formatDateTime } from "../lib/format";
import type { Invite } from "../lib/types";
import { QrCode } from "../party/QrCode";
import { Button } from "../ui/Button";
import { CopyField } from "../ui/CopyField";
import { GroupHead } from "../ui/Setting";
import { Spinner } from "../ui/Spinner";
import { useInvites } from "./stats";

const messages = defineMessages({
  en: {
    heading: "Invites",
    intro: "Each link creates one account.",
    create: "Create invite",
    inviteLink: "Invite link",
    qr: "QR code of the invite link",
    expires: "Expires {when}",
    revoke: "Revoke",
    empty: "No open invites.",
  },
  de: {
    heading: "Einladungen",
    intro: "Jeder Link ergibt ein Konto.",
    create: "Einladung erstellen",
    inviteLink: "Einladungslink",
    qr: "QR-Code des Einladungslinks",
    expires: "Läuft ab {when}",
    revoke: "Widerrufen",
    empty: "Keine offenen Einladungen.",
  },
});

export function InvitesSection() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [newInvite, setNewInvite] = useState<Invite | null>(null);

  const invites = useInvites();

  const createInvite = useMutation({
    mutationFn: () => api.post<Invite>("/api/invites"),
    onSuccess: (invite) => {
      setNewInvite(invite);
      void queryClient.invalidateQueries({ queryKey: ["admin", "invites"] });
    },
  });

  const revokeInvite = useMutation({
    mutationFn: (token: string) => api.delete<void>(`/api/invites/${token}`),
    onSuccess: (_, token) => {
      setNewInvite((current) => (current?.token === token ? null : current));
      void queryClient.invalidateQueries({ queryKey: ["admin", "invites"] });
    },
  });

  const open = (invites.data ?? []).filter((invite) => invite.token !== newInvite?.token);
  const row = (invite: Invite, isNew: boolean) => (
    <li key={invite.token} className="space-y-3">
      <CopyField id={`admin-invite-${invite.token}`} label={t("inviteLink")} value={invite.url} />
      {isNew && <QrCode value={invite.url} label={t("qr")} className="w-full max-w-48" />}
      <div className="flex items-center justify-between gap-3">
        <p className="text-sm text-text-muted">{t("expires", { when: formatDateTime(invite.expires_at, locale) })}</p>
        <Button size="sm" disabled={revokeInvite.isPending} onClick={() => revokeInvite.mutate(invite.token)}>
          <X size={14} aria-hidden="true" />
          {t("revoke")}
        </Button>
      </div>
    </li>
  );

  return (
    <section className="space-y-3">
      <GroupHead
        title={t("heading")}
        hint={t("intro")}
        action={
          <Button variant="primary" size="sm" className="pointer-coarse:min-h-11" disabled={createInvite.isPending} onClick={() => createInvite.mutate()}>
            <Plus size={16} aria-hidden="true" />
            {t("create")}
          </Button>
        }
      />
      {[createInvite.error, revokeInvite.error, invites.error].map(
        (error, index) =>
          error && (
            <p key={index} className="text-sm text-danger" role="alert">
              {errorMessage(error, locale)}
            </p>
          ),
      )}
      {invites.isPending && <Spinner />}
      {invites.data && open.length === 0 && newInvite === null && <p className="text-sm text-text-muted">{t("empty")}</p>}
      <ul className="card rows">
        {newInvite !== null && row(newInvite, true)}
        {open.map((invite) => row(invite, false))}
      </ul>
    </section>
  );
}
