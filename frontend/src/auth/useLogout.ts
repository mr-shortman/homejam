import { useState } from "react";
import { useQueryClient } from "@tanstack/react-query";
import { useNavigate } from "react-router";
import { api } from "../lib/api";
import { clearApiCache } from "../lib/apiCache";
import { useExchangeUpload } from "../exchange/upload";
import { useUploader } from "../import/uploader";
import { useInstant } from "../player/instant";
import { playerSync } from "../player/session";

export function useLogout(): { logout: () => Promise<void>; pending: boolean } {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [pending, setPending] = useState(false);

  async function logout() {
    if (pending) return;
    setPending(true);
    try {
      useInstant.getState().forget();
      playerSync.loggedOut();
      useUploader.getState().cancel();
      useExchangeUpload.getState().cancel();
      await api.post("/api/auth/logout");
      await clearApiCache();
      queryClient.clear();
      navigate("/login", { replace: true });
    } finally {
      setPending(false);
    }
  }

  return { logout, pending };
}
