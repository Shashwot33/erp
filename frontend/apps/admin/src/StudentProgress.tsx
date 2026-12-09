import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { RequestApi } from "./useSession";

type Progress = {
  attendance: { month: string; status: string; total: number }[];
  results: { id: string; name: string; published_on: string; score_basis_points: number }[];
  homework_assigned: number;
  homework_submitted: number;
};

export function StudentProgress({ student, request }: { student: string; request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const [open, setOpen] = useState(false);
  const report = useQuery({
    queryKey: ["student-progress", student],
    queryFn: () => request<Progress>(`students/${student}/progress/`),
    enabled: open,
    retry: false,
  });
  const percent = new Intl.NumberFormat(i18n.language, { style: "percent", maximumFractionDigits: 2 });
  return <details className="rounded-md border border-border p-3" onToggle={(event) => setOpen(event.currentTarget.open)}>
    <summary className="cursor-pointer font-semibold">{t("studentProgress")}</summary>
    {open && report.isPending && <p role="status">{t("loading")}</p>}
    {report.isError && <p role="alert">{t("requestFailed")}</p>}
    {report.data && <div className="mt-3 grid gap-3">
      <p>{t("studentProgressHomework", {
        submitted: report.data.homework_submitted, assigned: report.data.homework_assigned,
      })}</p>
      <section>
        <h4 className="font-semibold">{t("studentProgressAttendance")}</h4>
        {report.data.attendance.length === 0 && <p>{t("emptyRecords")}</p>}
        <ul>{report.data.attendance.map((row) => <li key={`${row.month}:${row.status}`}>
          <time dateTime={row.month.slice(0, 7)}>{row.month.slice(0, 7)}</time>
          {" · "}{t(`studentRecordAttendance_${row.status}`)}{" · "}{row.total}
        </li>)}</ul>
      </section>
      <section>
        <h4 className="font-semibold">{t("studentRecordPublishedResults")}</h4>
        {report.data.results.length === 0 && <p>{t("emptyRecords")}</p>}
        <ul>{report.data.results.map((row) => <li key={row.id}>
          <time dateTime={row.published_on}>{row.published_on}</time>
          {" · "}{row.name}{" · "}{percent.format(row.score_basis_points / 10000)}
        </li>)}</ul>
      </section>
    </div>}
  </details>;
}
