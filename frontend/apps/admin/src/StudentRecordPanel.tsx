import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { formatNpr } from "./formatNpr";
import { StudentProgress } from "./StudentProgress";
import { WalletCardControls } from "./WalletCardControls";
import type { RequestApi } from "./useSession";

type RecordData = {
  can_manage_wallet_card?: boolean;
  can_manage_wallet_daily_limit?: boolean;
  can_manage_wallet_credit_limit?: boolean;
  can_print_id?: boolean;
  can_view_analytics?: boolean;
  onboarding_status?: "pending" | "retrying" | "processed" | null;
  transport_proposal?: { bus: string; stop: string } | null;
  academic_year: string | null;
  class_name: string | null;
  section: string | null;
  attendance: Record<string, number> | null;
  fee_balance_paisa: string | null;
  results: { name: string; score_basis_points: number; published_on: string }[];
  history: { action: string; at: string }[];
};

export function StudentRecordPanel({ student, tab, request, download }: {
  student: string;
  tab: "profile" | "attendance" | "fees";
  request: RequestApi;
  download?: (path: string, data: unknown) => Promise<Blob>;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN";
  const integers = new Intl.NumberFormat(language);
  const record = useQuery({
    queryKey: ["school", "student", student, "record"],
    queryFn: () => request<RecordData>(`students/${student}/record/`),
    retry: false,
  });
  const print = useMutation({
    mutationFn: async () => {
      if (!download) return;
      const pdf = await download("school/students/id-cards/", {
        student_ids: [student], layout: "card", language: i18n.resolvedLanguage === "ne" ? "ne" : "en",
      });
      const url = URL.createObjectURL(pdf);
      const link = document.createElement("a");
      link.href = url;
      link.download = "student-id-card.pdf";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  });
  if (record.isPending) return <p role="status">{t("loading")}</p>;
  if (record.isError) return <p role="alert">{t("requestFailed")}</p>;
  const data = record.data;
  if (tab === "fees") {
    if (data.fee_balance_paisa === null) return <p>{t("studentRecordUnavailable")}</p>;
    const balance = formatNpr(data.fee_balance_paisa, language);
    return <dl><dt>{t("studentRecordBalance")}</dt><dd className="text-xl font-bold">{balance}</dd></dl>;
  }
  if (tab === "attendance") {
    if (data.attendance === null) return <p>{t("studentRecordUnavailable")}</p>;
    return <section>
      <h3 className="font-semibold">{t("studentRecordMonthlyAttendance")}</h3>
      <dl className="grid grid-cols-2 gap-2">
        {["present", "absent", "late", "leave"].map((status) => (
          <div key={status}><dt>{t(`studentRecordAttendance_${status}`)}</dt><dd>{integers.format(data.attendance?.[status] ?? 0)}</dd></div>
        ))}
      </dl>
    </section>;
  }
  const scores = new Intl.NumberFormat(language, { style: "percent", maximumFractionDigits: 2 });
  return <div className="mt-4 grid gap-4">
    {data.academic_year && <p>{data.academic_year} · {data.class_name} · {data.section}</p>}
    {data.onboarding_status && <p>{t(`onboarding_${data.onboarding_status}`)}</p>}
    {data.transport_proposal && <p>{t("transportProposal", data.transport_proposal)}</p>}
    {data.results.length > 0 && (
      <section>
        <h3 className="font-semibold">{t("studentRecordPublishedResults")}</h3>
        <ul>{data.results.map((row, index) => (
          <li key={index}>{row.name} · {scores.format(row.score_basis_points / 10000)} · <time dateTime={row.published_on}>{row.published_on}</time></li>
        ))}</ul>
      </section>
    )}
    {data.can_view_analytics && <StudentProgress key={student} student={student} request={request} />}
    {data.can_print_id && download && <div>
      <button type="button" className="rounded-md border border-border px-3 py-2" disabled={print.isPending}
        onClick={() => print.mutate()}>{t("studentIdDownload")}</button>
      {print.isError && <p role="alert">{t("requestFailed")}</p>}
    </div>}
    {data.can_manage_wallet_card && <WalletCardControls key={student} student={student} request={request}
      canSetLimit={data.can_manage_wallet_daily_limit} canSetCredit={data.can_manage_wallet_credit_limit} />}
    {data.history.length > 0 && (
      <section>
        <h3 className="font-semibold">{t("studentRecordChangeHistory")}</h3>
        <ul>{data.history.map((row, index) => (
          <li key={index}>{t(`studentRecordAction_${row.action}`)} · <time dateTime={row.at}>{new Date(row.at).toLocaleString(language)}</time></li>
        ))}</ul>
      </section>
    )}
  </div>;
}
