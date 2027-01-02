/** Settings → Account: change the password, in a dialog. */
import { useId, useState, type FormEvent } from "react";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import { MIN_PASSWORD_LENGTH } from "../lib/password";
import { Button } from "../ui/Button";
import { Dialog, DialogFooter } from "../ui/Dialog";
import { SettingRow } from "../ui/Setting";

const messages = defineMessages({
  en: {
    password: "Password",
    hint: "Your other devices then have to log in again.",
    currentPassword: "Current password",
    newPassword: "New password",
    repeatPassword: "Repeat new password",
    change: "Change password",
    cancel: "Cancel",
    mismatch: "The new passwords do not match.",
    tooShort: "The password needs at least 10 characters.",
    changed: "Password changed.",
  },
  de: {
    password: "Passwort",
    hint: "Deine anderen Geräte müssen sich danach neu anmelden.",
    currentPassword: "Aktuelles Passwort",
    newPassword: "Neues Passwort",
    repeatPassword: "Neues Passwort wiederholen",
    change: "Passwort ändern",
    cancel: "Abbrechen",
    mismatch: "Die neuen Passwörter stimmen nicht überein.",
    tooShort: "Das Passwort braucht mindestens 10 Zeichen.",
    changed: "Passwort geändert.",
  },
});

export function PasswordSetting() {
  const t = useT(messages);
  const [open, setOpen] = useState(false);
  const [changed, setChanged] = useState(false);
  return (
    <SettingRow
      title={t("password")}
      hint={
        changed ? (
          <span role="status" className="text-accent">
            {t("changed")}
          </span>
        ) : (
          t("hint")
        )
      }
    >
      <Button onClick={() => setOpen(true)}>{t("change")}</Button>
      {open && <PasswordDialog onChanged={() => setChanged(true)} onClose={() => setOpen(false)} />}
    </SettingRow>
  );
}

function PasswordDialog({ onChanged, onClose }: { onChanged: () => void; onClose: () => void }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const queryClient = useQueryClient();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [repeated, setRepeated] = useState("");
  const [problem, setProblem] = useState<"mismatch" | "tooShort" | null>(null);
  const change = useMutation({
    mutationFn: () => api.post<void>("/api/me/password", { current_password: current, new_password: next }),
    onSuccess: () => {
      // Changing the password revokes every other session; refetch so the list stays truthful.
      void queryClient.invalidateQueries({ queryKey: ["sessions"] });
      onChanged();
      onClose();
    },
  });

  function handleSubmit(event: FormEvent) {
    event.preventDefault();
    const found = next !== repeated ? "mismatch" : next.length < MIN_PASSWORD_LENGTH ? "tooShort" : null;
    setProblem(found);
    if (found === null) change.mutate();
    else change.reset();
  }

  const error = problem !== null ? t(problem) : change.isError ? errorMessage(change.error, locale) : null;
  return (
    <Dialog open onClose={onClose} title={t("change")}>
      <form className="space-y-4" onSubmit={handleSubmit}>
        <PasswordField label={t("currentPassword")} autoComplete="current-password" value={current} onChange={setCurrent} />
        <PasswordField label={t("newPassword")} autoComplete="new-password" value={next} onChange={setNext} />
        <PasswordField label={t("repeatPassword")} autoComplete="new-password" value={repeated} onChange={setRepeated} />
        {error !== null && (
          <p className="text-sm text-danger" role="alert">
            {error}
          </p>
        )}
        <DialogFooter>
          <Button variant="ghost" onClick={onClose}>
            {t("cancel")}
          </Button>
          <Button type="submit" variant="primary" disabled={change.isPending}>
            {t("change")}
          </Button>
        </DialogFooter>
      </form>
    </Dialog>
  );
}

interface PasswordFieldProps {
  label: string;
  autoComplete: "current-password" | "new-password";
  value: string;
  onChange: (value: string) => void;
}

function PasswordField({ label, autoComplete, value, onChange }: PasswordFieldProps) {
  const id = useId();
  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        type="password"
        className="field mt-1.5"
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete={autoComplete}
        required
      />
    </div>
  );
}
