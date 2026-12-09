import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { RequestApi } from "./useSession";

type RecordData = {
  academic_year: string | null;
  class_name: string | null;
  section: string | null;
  attendance: Record<string, number> | null;
  fee_balance_paisa: string | null;
  results: { name: string; score_basis_points: number; published_on: string }[];
  history: { action: string; at: string }[];
};

export function StudentRecordPanel({ student, tab, request }: {
  student: string;
  tab: "profile" | "attendance" | "fees";
  request: RequestApi;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN";
  const integers = new Intl.NumberFormat(language);
  const record = useQuery({
    queryKey: ["school", "student", student, "record"],
    queryFn: () => request<RecordData>(`students/${student}/record/`),
    retry: false,
  });
  if (record.isPending) return <p role="status">{t("loading")}</p>;
  if (record.isError) return <p role="alert">{t("requestFailed")}</p>;
  const data = record.data;
  if (tab === "fees") {
    if (data.fee_balance_paisa === null) return <p>{t("studentRecordUnavailable")}</p>;
    const amount = BigInt(data.fee_balance_paisa);
    const absolute = amount < 0n ? -amount : amount;
    const decimals = new Intl.NumberFormat(language, { minimumIntegerDigits: 2 });
    const balance = `Rs. ${amount < 0n ? "-" : ""}${integers.format(absolute / 100n)}.${decimals.format(absolute % 100n)}`;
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
    {data.results.length > 0 && (
      <section>
        <h3 className="font-semibold">{t("studentRecordPublishedResults")}</h3>
        <ul>{data.results.map((row, index) => (
          <li key={index}>{row.name} · {scores.format(row.score_basis_points / 10000)} · <time dateTime={row.published_on}>{row.published_on}</time></li>
        ))}</ul>
      </section>
    )}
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
