/** The card of the home page that leads to the explore page. */
import { ChevronRight, Compass } from "lucide-react";
import { Link } from "react-router";
import { useT } from "../i18n";
import { Thumbnail } from "../ytmusic/Thumbnail";
import { messages } from "./messages";

const TILTS = ["-rotate-6", "rotate-3", "-rotate-2", "rotate-6"];

export function ExploreCard({ covers }: { covers: string[] }) {
  const t = useT(messages);
  return (
    <Link
      to="/explore"
      className="hero group flex min-h-28 items-center gap-4 overflow-hidden rounded-3xl p-4 text-left md:p-5.5"
    >
      <span className="flex size-12 shrink-0 items-center justify-center rounded-full bg-accent text-on-accent">
        <Compass size={24} aria-hidden="true" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-2xl font-semibold tracking-tight">{t("explore")}</span>
        <span className="mt-0.5 line-clamp-2 text-sm text-text-muted">{t("cardNote")}</span>
      </span>
      {covers.length > 0 && (
        <span className="hidden shrink-0 -space-x-5 pr-2 sm:flex" aria-hidden="true">
          {covers.map((url, index) => (
            <Thumbnail
              key={url}
              url={url}
              className={`size-20 rounded-2xl shadow-float transition-transform group-hover:-translate-y-1 motion-reduce:transition-none ${TILTS[index % TILTS.length]}`}
            />
          ))}
        </span>
      )}
      <ChevronRight size={20} className="shrink-0 text-text-muted" aria-hidden="true" />
    </Link>
  );
}
