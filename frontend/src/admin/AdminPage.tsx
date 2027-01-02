/** Admin area: one page per address, `/admin/:section`, in the frame of the settings. */
import { Navigate, useParams } from "react-router";
import { ADMIN_SECTIONS, SettingsLayout, type AdminSection } from "../settings/SettingsLayout";
import { AnalyzersSection } from "./AnalyzersSection";
import { DownloadsPage } from "./DownloadsPage";
import { InvitesSection } from "./InvitesSection";
import { MusicFoldersSection } from "./MusicFoldersSection";
import { NodesSection } from "./nodes/NodesSection";
import { OverviewPage } from "./OverviewPage";
import { TransferSection } from "./TransferSection";
import { UsersSection } from "./UsersSection";

function isSection(value: string): value is AdminSection {
  return ADMIN_SECTIONS.some((section) => section === value);
}

export function AdminPage() {
  const { section = "overview" } = useParams<{ section?: string }>();
  if (!isSection(section)) return <Navigate to="/admin" replace />;
  return (
    <SettingsLayout active={section}>
      <Section section={section} />
    </SettingsLayout>
  );
}

function Section({ section }: { section: AdminSection }) {
  switch (section) {
    case "overview":
      return <OverviewPage />;
    case "users":
      return (
        <>
          <UsersSection />
          <InvitesSection />
        </>
      );
    case "music":
      return (
        <>
          <MusicFoldersSection />
          <TransferSection />
        </>
      );
    case "downloads":
      return <DownloadsPage />;
    case "nodes":
      return <NodesSection />;
    case "analysis":
      return <AnalyzersSection />;
  }
}
