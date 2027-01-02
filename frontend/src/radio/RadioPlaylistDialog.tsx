/** Makes a playlist of a radio, with all of its songs. */
import { defineMessages, useT } from "../i18n";
import type { Radio } from "../lib/types";
import { MakePlaylistDialog } from "../playlists/MakePlaylistDialog";
import { useRadioPlaylist } from "./actions";

const messages = defineMessages({
  en: {
    heading: "Make a playlist",
    hint: "All songs of the radio stay in your library, also the skipped ones. What is still missing is downloaded. The radio itself stays as it is.",
  },
  de: {
    heading: "Zur Playlist machen",
    hint: "Alle Songs des Radios bleiben in deiner Bibliothek, auch die übersprungenen. Was noch fehlt, wird heruntergeladen. Das Radio selbst bleibt, wie es ist.",
  },
});

interface RadioPlaylistDialogProps {
  radio: Radio;
  onClose: () => void;
}

/** Mounted only while it is open. */
export function RadioPlaylistDialog({ radio, onClose }: RadioPlaylistDialogProps) {
  const t = useT(messages);
  return (
    <MakePlaylistDialog
      title={t("heading")}
      hint={t("hint")}
      suggestion={`Radio: ${radio.title}`}
      create={useRadioPlaylist(radio)}
      onClose={onClose}
    />
  );
}
