/** A value to take elsewhere, with a button that copies it. */
import { useRef, useState } from "react";
import { Copy } from "lucide-react";
import { defineMessages, useT } from "../i18n";
import { Button } from "./Button";

const messages = defineMessages({
  en: { copy: "Copy", copied: "Copied.", copyFallback: "Press Ctrl+C to copy" },
  de: { copy: "Kopieren", copied: "Kopiert.", copyFallback: "Strg+C zum Kopieren drücken" },
});

export function CopyField({ id, label, value }: { id: string; label: string; value: string }) {
  const t = useT(messages);
  const [state, setState] = useState<{ value: string; copied: boolean } | null>(null);
  const input = useRef<HTMLInputElement>(null);

  function showFallback() {
    // Clipboard API unavailable (e.g. insecure origin): select the text so Ctrl+C works.
    input.current?.select();
    setState({ value, copied: false });
  }

  function handleCopy() {
    try {
      void navigator.clipboard
        .writeText(value)
        .then(() => setState({ value, copied: true }))
        .catch(showFallback);
    } catch {
      // navigator.clipboard is undefined on insecure origins: accessing writeText throws synchronously.
      showFallback();
    }
  }

  return (
    <div>
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      <div className="mt-1 flex gap-2">
        <input
          id={id}
          ref={input}
          readOnly
          className="field min-w-0 flex-1"
          value={value}
          onFocus={(event) => event.target.select()}
        />
        <Button variant="secondary" onClick={handleCopy}>
          <Copy size={14} aria-hidden="true" />
          {t("copy")}
        </Button>
      </div>
      {state?.value === value && (
        <p className={`mt-1 text-sm ${state.copied ? "text-accent" : "text-text-muted"}`} role="status">
          {t(state.copied ? "copied" : "copyFallback")}
        </p>
      )}
    </div>
  );
}
