/** Settings → Offline: the switch of the offline mode. */
import { useState } from "react";
import { defineMessages, useT } from "../i18n";
import { useConnection } from "../lib/connection";
import { partyOf, useParty } from "../party/sync";
import { ConfirmDialog } from "../ui/Dialog";
import { SettingGroup, SwitchRow } from "../ui/Setting";
import { offlineSupported } from "./files";
import { switchOfflineMode } from "./mode";
import { useOffline } from "./store";

const messages = defineMessages({
  en: {
    title: "Offline mode",
    hint: "This device uses no internet and only plays what is downloaded on it. Other devices cannot control it meanwhile.",
    empty: "Nothing is downloaded yet, so there would be nothing to play.",
    partyTitle: "Leave the party?",
    partyMessage: "In offline mode this device cannot be part of a party.",
    partyConfirm: "Leave and go offline",
  },
  de: {
    title: "Offlinemodus",
    hint: "Dieses Gerät nutzt kein Internet und spielt nur, was darauf heruntergeladen ist. Andere Geräte können es so lange nicht steuern.",
    empty: "Es ist noch nichts heruntergeladen, also gäbe es nichts zu hören.",
    partyTitle: "Party verlassen?",
    partyMessage: "Im Offlinemodus kann dieses Gerät nicht in einer Party sein.",
    partyConfirm: "Verlassen und offline gehen",
  },
});

export function OfflineModeSetting() {
  const t = useT(messages);
  const on = useConnection((state) => state.offlineMode);
  const empty = useOffline((state) => state.available.size === 0);
  const inParty = useParty((state) => partyOf(state) !== null);
  const [wanted, setWanted] = useState<boolean | null>(null);
  const [confirmOpen, setConfirmOpen] = useState(false);
  if (!offlineSupported()) return null;

  async function change(next: boolean) {
    // Saying goodbye to the server takes a moment.
    setWanted(next);
    await switchOfflineMode(next);
    setWanted(null);
  }

  return (
    <SettingGroup>
      <SwitchRow
        title={t("title")}
        hint={`${t("hint")}${empty && !on ? ` ${t("empty")}` : ""}`}
        checked={wanted ?? on}
        disabled={wanted !== null}
        onChange={(checked) => {
          if (checked && inParty) setConfirmOpen(true);
          else void change(checked);
        }}
      />
      <ConfirmDialog
        open={confirmOpen}
        title={t("partyTitle")}
        message={t("partyMessage")}
        confirmLabel={t("partyConfirm")}
        onConfirm={() => void change(true)}
        onClose={() => setConfirmOpen(false)}
      />
    </SettingGroup>
  );
}
