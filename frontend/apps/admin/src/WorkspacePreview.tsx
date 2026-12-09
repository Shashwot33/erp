import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { RequestApi } from "./useSession";

type Summary = {
  enabled: boolean;
  year: string | null;
  courses: number;
  roster_entries: number;
  exam_events: number;
};

export function WorkspacePreview({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const preview = useQuery({
    queryKey: ["workspace-preview"],
    queryFn: () => request<Summary>("school/workspace/preview/"),
    retry: false,
  });
  return <section className="grid gap-3 rounded-lg border border-border bg-background p-5">
    <h2 className="text-xl font-semibold">{t("workspacePreview")}</h2>
    {preview.isPending && <p role="status">{t("loading")}</p>}
    {preview.isError && <p role="alert">{t("requestFailed")}</p>}
    {preview.data && !preview.data.enabled && <p>{t("workspacePreviewDisabled")}</p>}
    {preview.data?.enabled && <>
      <p>{t("workspacePreviewSimulation")}</p>
      {preview.data.year ? <>
        <h3 className="font-semibold">{preview.data.year}</h3>
        <dl className="grid gap-3 sm:grid-cols-3">
          <div><dt>{t("workspaceCourses")}</dt><dd>{preview.data.courses}</dd></div>
          <div><dt>{t("workspaceRoster")}</dt><dd>{preview.data.roster_entries}</dd></div>
          <div><dt>{t("workspaceEvents")}</dt><dd>{preview.data.exam_events}</dd></div>
        </dl>
      </> : <p>{t("emptyRecords")}</p>}
    </>}
  </section>;
}
