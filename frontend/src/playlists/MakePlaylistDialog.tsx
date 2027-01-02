/** Asks for the name of a playlist that is made of other songs, and opens it. */
import { useState } from "react";
import type { UseMutationResult } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import type { Playlist } from "../lib/types";
import { Button } from "../ui/Button";
import { Dialog } from "../ui/Dialog";

const messages = defineMessages({
  en: { nameLabel: "Name", cancel: "Cancel", create: "Create" },
  de: { nameLabel: "Name", cancel: "Abbrechen", create: "Erstellen" },
});

interface MakePlaylistDialogProps {
  title: string;
  /** What happens to the songs. */
  hint: string;
  /** The name that stands there at first. */
  suggestion: string;
  create: UseMutationResult<Playlist, Error, string>;
  onClose: () => void;
}

/** Mounted only while it is open. */
export function MakePlaylistDialog({ title, hint, suggestion, create, onClose }: MakePlaylistDialogProps) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const navigate = useNavigate();
  const [name, setName] = useState(() => suggestion.slice(0, 100));
  const disabled = name.trim() === "" || create.isPending;

  function submit() {
    create.mutate(name.trim(), {
      onSuccess: (playlist) => {
        onClose();
        void navigate(`/playlists/${playlist.id}`);
      },
    });
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t("cancel")}
          </Button>
          <Button variant="primary" disabled={disabled} onClick={submit}>
            {t("create")}
          </Button>
        </>
      }
    >
      <div className="space-y-3">
        <p className="text-sm wrap-anywhere text-text-muted">{hint}</p>
        <label className="block text-sm text-text-muted" htmlFor="make-playlist-name">
          {t("nameLabel")}
        </label>
        <input
          id="make-playlist-name"
          className="field"
          maxLength={100}
          value={name}
          onChange={(event) => setName(event.target.value)}
          onKeyDown={(event) => {
            if (event.key !== "Enter") return;
            event.preventDefault();
            if (!disabled) submit();
          }}
        />
        {create.error && (
          <p role="alert" className="text-sm text-danger">
            {errorMessage(create.error, locale)}
          </p>
        )}
      </div>
    </Dialog>
  );
}
