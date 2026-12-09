import { useTranslation } from "react-i18next";

import { formatNpr } from "./formatNpr";

export type StaffAttendance = { id: string; recorded_at: string; direction: "in" | "out" };
export type StaffPayroll = { month: string; gross: string; deductions: string; net: string };

export function StaffSummary({ attendance, payroll }: {
  attendance?: StaffAttendance[];
  payroll?: StaffPayroll;
}) {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN";
  const timestamp = new Intl.DateTimeFormat(language, {
    dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kathmandu",
  });
  return (
    <>
      {attendance && <section className="grid gap-2">
        <h4 className="font-semibold">{t("staffAttendance")}</h4>
        {attendance.length === 0 && <p>{t("emptyRecords")}</p>}
        <ul>{attendance.map((entry) => <li key={entry.id}>
          <time dateTime={entry.recorded_at}>{timestamp.format(new Date(entry.recorded_at))}</time>
          {" · "}{t(`staffAttendance_${entry.direction}`)}
        </li>)}</ul>
      </section>}
      {payroll && <section className="grid gap-2">
        <h4 className="font-semibold">{t("staffPayroll")}</h4>
        <time dateTime={payroll.month.slice(0, 7)}>{payroll.month.slice(0, 7)}</time>
        <dl>{(["gross", "deductions", "net"] as const).map((field) => (
          <div key={field}><dt>{t(`staffPayroll_${field}`)}</dt><dd>{formatNpr(payroll[field], language)}</dd></div>
        ))}</dl>
      </section>}
    </>
  );
}
