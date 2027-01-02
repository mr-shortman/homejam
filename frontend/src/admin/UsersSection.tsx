/** Admin user management: role changes and deletion. */
import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useMe } from "../auth/useMe";
import { defineMessages, useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { api } from "../lib/api";
import type { AdminUser, Role, User } from "../lib/types";
import { IconButton } from "../ui/Button";
import { ConfirmDialog } from "../ui/Dialog";
import { GroupHead } from "../ui/Setting";
import { Spinner } from "../ui/Spinner";

const messages = defineMessages({
  en: {
    heading: "Users",
    role: "Role",
    roleUser: "User",
    roleAdmin: "Admin",
    tracks: "{count} songs",
    track: "1 song",
    since: "since {when}",
    you: "You",
    delete: "Delete",
    deleteTitle: "Delete user",
    deleteMessage:
      "Delete {username}? Their playlists, likes and history are deleted; imported tracks stay and can then only be deleted by admins.",
  },
  de: {
    heading: "Nutzer",
    role: "Rolle",
    roleUser: "Nutzer",
    roleAdmin: "Admin",
    tracks: "{count} Songs",
    track: "1 Song",
    since: "seit {when}",
    you: "Du",
    delete: "Löschen",
    deleteTitle: "Nutzer löschen",
    deleteMessage:
      "{username} löschen? Die Playlists, Likes und der Verlauf werden gelöscht; importierte Titel bleiben und können dann nur von Admins gelöscht werden.",
  },
});

export function UsersSection() {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  const me = useMe();
  const queryClient = useQueryClient();
  const [deleteTarget, setDeleteTarget] = useState<AdminUser | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  const users = useQuery({
    queryKey: ["admin", "users"],
    queryFn: () => api.get<AdminUser[]>("/api/users"),
  });

  const patchRole = useMutation({
    mutationFn: ({ id, role }: { id: number; role: Role }) =>
      api.patch<User>(`/api/users/${id}`, { role }),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["me"] });
    },
    onError: (error) => setActionError(errorMessage(error, locale)),
  });

  const deleteUser = useMutation({
    mutationFn: (id: number) => api.delete<void>(`/api/users/${id}`),
    onSuccess: () => {
      setActionError(null);
      void queryClient.invalidateQueries({ queryKey: ["admin", "users"] });
      void queryClient.invalidateQueries({ queryKey: ["admin", "stats"] });
    },
    onError: (error) => setActionError(errorMessage(error, locale)),
  });

  return (
    <section className="space-y-3">
      <GroupHead title={t("heading")} />
      {users.isPending && <Spinner />}
      {users.isError && (
        <p className="text-sm text-danger">{errorMessage(users.error, locale)}</p>
      )}
      {users.data && (
        <ul className="card rows">
          {users.data.map((user) => (
            <li key={user.id} className="flex items-center gap-3">
              <span
                aria-hidden="true"
                className="flex size-10 shrink-0 items-center justify-center rounded-full bg-surface-hover font-semibold uppercase max-sm:hidden"
              >
                {user.username.slice(0, 1)}
              </span>
              <div className="min-w-0 flex-1">
                <div className="truncate font-medium">{user.username}</div>
                <div className="text-sm text-text-muted">
                  {[
                    me.data?.id === user.id && t("you"),
                    user.track_count === 1 ? t("track") : t("tracks", { count: user.track_count.toLocaleString(locale) }),
                    t("since", { when: new Date(user.created_at).toLocaleDateString(locale) }),
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </div>
              </div>
              <select
                aria-label={`${t("role")}: ${user.username}`}
                className="field w-auto shrink-0 py-2 text-sm"
                value={user.role}
                disabled={patchRole.isPending}
                onChange={(event) => patchRole.mutate({ id: user.id, role: event.target.value as Role })}
              >
                <option value="user">{t("roleUser")}</option>
                <option value="admin">{t("roleAdmin")}</option>
              </select>
              {me.data?.id === user.id ? (
                <span className="size-9 shrink-0 pointer-coarse:size-11" />
              ) : (
                <IconButton label={`${t("delete")}: ${user.username}`} size="sm" onClick={() => setDeleteTarget(user)}>
                  <Trash2 size={18} aria-hidden="true" />
                </IconButton>
              )}
            </li>
          ))}
        </ul>
      )}
      {actionError !== null && (
        <p className="text-sm text-danger" role="alert">
          {actionError}
        </p>
      )}
      <ConfirmDialog
        open={deleteTarget !== null}
        title={t("deleteTitle")}
        message={deleteTarget ? t("deleteMessage", { username: deleteTarget.username }) : ""}
        confirmLabel={t("delete")}
        danger
        onConfirm={() => deleteUser.mutate(deleteTarget?.id ?? -1)}
        onClose={() => setDeleteTarget(null)}
      />
    </section>
  );
}