/** Notice on the home page for admins when something is wrong with a node. Hidden until something else is. */
import { useState } from "react";
import { TriangleAlert, X } from "lucide-react";
import { Link } from "react-router";
import { useMe } from "../../auth/useMe";
import { defineMessages, useT } from "../../i18n";
import { IconButton } from "../../ui/Button";
import { problemMessages } from "./messages";
import { useTroubledNodes } from "./useNodes";

const messages = defineMessages({
  en: { node: "Node {name}:", look: "Have a look", hide: "Hide" },
  de: { node: "Node {name}:", look: "Ansehen", hide: "Ausblenden" },
});

const STORAGE_KEY = "bs-hidden-node-problems";

function readHidden(): string {
  try {
    return localStorage.getItem(STORAGE_KEY) ?? "";
  } catch {
    return "";
  }
}

export function NodeNotice() {
  const t = useT(messages);
  const tProblem = useT(problemMessages);
  const troubled = useTroubledNodes();
  const [hidden, setHidden] = useState(readHidden);
  const me = useMe().data;
  // Two admins may share a browser.
  const state = `${me?.id}|` + troubled.map((node) => `${node.id}:${node.problems.join(",")}`).join(";");
  if (troubled.length === 0 || state === hidden) return null;

  function hide() {
    setHidden(state);
    try {
      localStorage.setItem(STORAGE_KEY, state);
    } catch {
      // Then it is only hidden until the page is loaded again.
    }
  }

  return (
    <section role="status" className="card flex items-start gap-3 text-left">
      <TriangleAlert size={20} aria-hidden="true" className="mt-0.5 shrink-0 text-danger" />
      <div className="min-w-0 flex-1 space-y-1 text-sm">
        {troubled.map((node) => (
          <p key={node.id} className="wrap-anywhere">
            <span className="font-medium">{t("node", { name: node.name })}</span> {tProblem(node.problems[0]!)}
          </p>
        ))}
        <Link to="/admin#nodes" className="inline-flex items-center font-medium text-accent pointer-coarse:min-h-11">
          {t("look")}
        </Link>
      </div>
      <IconButton label={t("hide")} size="sm" onClick={hide}>
        <X size={16} aria-hidden="true" />
      </IconButton>
    </section>
  );
}
