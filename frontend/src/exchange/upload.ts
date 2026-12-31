/** Sends the file of an import to the server, piece by piece. Lives outside the page, so that it goes on while the user
 * looks at something else. */
import { create } from "zustand";
import { ApiError, api, isUnreachable } from "../lib/api";
import type { ExchangeImport } from "../lib/types";

/** The connection may be gone for some minutes. */
const TRIES = 10;
const LONGEST_WAIT_MS = 30_000;

interface ExchangeUpload {
  /** The file on its way, null when there is none. */
  name: string | null;
  sent: number;
  size: number;
  error: unknown;
  /** Ends when the server has the whole file; `onChange` gets every answer. */
  start: (file: File, onChange: (state: ExchangeImport) => void) => Promise<void>;
  cancel: () => void;
}

function wait(ms: number): Promise<void> {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export const useExchangeUpload = create<ExchangeUpload>((set) => {
  /** Grows with every file and every cancel: what was started before no longer counts. */
  let round = 0;

  async function patiently<T>(own: number, send: () => Promise<T>): Promise<T> {
    for (let attempt = 0; ; attempt += 1) {
      try {
        return await send();
      } catch (error) {
        if (own !== round || attempt >= TRIES || !isUnreachable(error)) throw error;
        await wait(Math.min(1000 * 2 ** attempt, LONGEST_WAIT_MS));
        // Cancelled or logged out meanwhile.
        if (own !== round) throw error;
      }
    }
  }

  return {
    name: null,
    sent: 0,
    size: 0,
    error: null,
    start: async (file, onChange) => {
      round += 1;
      const own = round;
      set({ name: file.name, sent: 0, size: file.size, error: null });
      try {
        if (file.size === 0) throw new ApiError(422, "exchange_empty", "The file is empty");
        const body = { name: file.name.slice(-255), size: file.size };
        let state = await api.post<ExchangeImport>("/api/exchange/import", body);
        while (own === round && state.received < file.size) {
          const { id, received, part_bytes } = state;
          const part = file.slice(received, received + part_bytes, "application/octet-stream");
          // One that came although its answer got lost changes nothing: the answer says where to go on.
          state = await patiently(own, () =>
            api.put<ExchangeImport>(`/api/exchange/import/${id}/part?offset=${received}`, part),
          );
          if (own === round) set({ sent: state.received });
        }
        if (own !== round) return;
        onChange(state);
        set({ name: null });
      } catch (error) {
        if (own === round) set({ name: null, error });
      }
    },
    cancel: () => {
      round += 1;
      set({ name: null, sent: 0, size: 0, error: null });
    },
  };
});
