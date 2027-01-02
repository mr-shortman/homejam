/** Admin area → downloads: the part that reads YouTube, its cookies, and the imports of everybody. */
import { useLocale } from "../i18n";
import { errorMessage } from "../i18n/errors";
import { JobList } from "../import/JobList";
import { Spinner } from "../ui/Spinner";
import { CookiesSection } from "./CookiesSection";
import { useStats } from "./stats";
import { YtdlpSection } from "./YtdlpSection";

export function DownloadsPage() {
  const locale = useLocale((state) => state.locale);
  const stats = useStats();
  return (
    <>
      {stats.isPending && <Spinner />}
      {stats.isError && !stats.data && <p className="text-sm text-danger">{errorMessage(stats.error, locale)}</p>}
      {stats.data && (
        <>
          <YtdlpSection stats={stats.data} />
          <CookiesSection cookies={stats.data.cookies} />
        </>
      )}
      <JobList scope="all" />
    </>
  );
}
