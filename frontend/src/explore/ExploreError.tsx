import { Link } from "react-router";
import { useLocale, useT } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { messages } from "./messages";

/** Instead of a page that YouTube Music does not answer for. */
export function ExploreError({ error }: { error: unknown }) {
  const t = useT(messages);
  const locale = useLocale((state) => state.locale);
  return (
    <div className="page">
      <p className="text-sm text-danger" role="alert">
        {errorMessage(error, locale)}
      </p>
      <Link to="/explore" className="text-sm text-accent hover:underline">
        {t("back")}
      </Link>
    </div>
  );
}
