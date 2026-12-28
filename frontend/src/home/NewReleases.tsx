/** What came out lately of the artists the user likes, also what is not in the library. */
import { defineMessages, useT } from "../i18n";
import type { NewRelease } from "../lib/types";
import { CoverLink } from "../ui/CoverCard";
import { Row, rowCardClass } from "../ui/Row";
import { Thumbnail } from "../ytmusic/Thumbnail";

const messages = defineMessages({
  en: { title: "New releases", album: "Album", ep: "EP", single: "Single" },
  de: { title: "Neuerscheinungen", album: "Album", ep: "EP", single: "Single" },
});

export function NewReleases({ releases }: { releases: NewRelease[] }) {
  const t = useT(messages);
  if (releases.length === 0) return null;
  return (
    <Row title={t("title")}>
      {releases.map((release) => (
        <div key={release.browse_id} className={rowCardClass}>
          <CoverLink
            to={release.album_id === null ? `/ytmusic/albums/${release.browse_id}` : `/albums/${release.album_id}`}
            cover={<Thumbnail url={release.thumbnail_url} className="h-full w-full" />}
            title={release.title}
            subtitle={`${t(release.kind)} · ${release.artists.join(", ")}`}
          />
        </div>
      ))}
    </Row>
  );
}
