import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

type Rows<T> = { results: T[] };
type TrialRow = {
  account_code: string;
  account_name: string;
  debit_total: number;
  credit_total: number;
};
type LedgerRow = {
  id: string;
  date: string;
  reference: string;
  memo: string;
  account_code: string;
  account_name: string;
  debit: number;
  credit: number;
};
type EmiPlan = {
  id: string;
  invoice_id: string;
  balance: number;
  grace_days: number;
  reminder_days_before: number;
  status: string;
  installments: { id: string; number: number; due_on: string; amount: number }[];
};
type DownloadApi = (path: string, data: unknown, method?: string) => Promise<Blob>;
type View = "trial" | "ledger" | "emi";

function todayInNepal(): string {
  return new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kathmandu" }).format(new Date());
}

function money(value: number, language: string): string {
  return new Intl.NumberFormat(language, { style: "currency", currency: "NPR" }).format(value / 100);
}

export function FinanceDesk({
  request,
  download,
}: {
  request: RequestApi;
  download?: DownloadApi;
}) {
  const { t, i18n } = useTranslation();
  const client = useQueryClient();
  const [view, setView] = useState<View>("trial");
  const [asOf, setAsOf] = useState(todayInNepal);
  const [start, setStart] = useState(todayInNepal);
  const [end, setEnd] = useState(todayInNepal);
  const [format, setFormat] = useState<"csv" | "xml">("csv");
  const [invoiceId, setInvoiceId] = useState("");
  const [exportError, setExportError] = useState(false);
  const trial = useQuery({
    queryKey: ["finance", "trial", asOf],
    queryFn: () => request<Rows<TrialRow>>("finance/reports/trial-balance/", { as_of: asOf }),
    enabled: view === "trial" && Boolean(asOf),
    retry: false,
  });
  const ledger = useQuery({
    queryKey: ["finance", "ledger", start, end],
    queryFn: () => request<Rows<LedgerRow>>("finance/reports/ledger/", { start, end }),
    enabled: view === "ledger" && Boolean(start && end),
    retry: false,
  });
  const plans = useQuery({
    queryKey: ["finance", "emi-plans"],
    queryFn: () => request<Rows<EmiPlan>>("finance/emi-plans/"),
    enabled: view === "emi",
    retry: false,
  });
  const createPlan = useMutation({
    mutationFn: (body: {
      invoice: string;
      due_dates: string[];
      grace_days: number;
      reminder_days_before: number;
    }) => request<EmiPlan>(`finance/invoices/${body.invoice}/emi-plan/`, {
      due_dates: body.due_dates,
      grace_days: body.grace_days,
      reminder_days_before: body.reminder_days_before,
    }),
    onSuccess: () => {
      setInvoiceId("");
      void client.invalidateQueries({ queryKey: ["finance", "emi-plans"] });
    },
  });

  function submitPlan(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    createPlan.mutate({
      invoice: invoiceId,
      due_dates: [String(form.get("due1")), String(form.get("due2")), String(form.get("due3"))],
      grace_days: Number(form.get("grace_days")),
      reminder_days_before: Number(form.get("reminder_days_before")),
    });
  }

  async function exportTally() {
    if (!download || start > end) return;
    try {
      const file = await download("finance/reports/tally-export/", { start, end, format });
      const url = URL.createObjectURL(file);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = `tally-${start}-${end}.${format}`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setExportError(false);
    } catch {
      setExportError(true);
    }
  }

  return (
    <section className="rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("accountantFinance")}</h2>
      <nav className="my-4 flex flex-wrap gap-2" aria-label={t("accountantFinance")}>
        {(["trial", "ledger", "emi"] as const).map((item) => (
          <button key={item} type="button" className={control} aria-pressed={view === item} onClick={() => setView(item)}>
            {t(item === "trial" ? "trialBalance" : item === "ledger" ? "ledger" : "emiPlans")}
          </button>
        ))}
      </nav>

      {view === "trial" && (
        <>
          <label className="grid max-w-xs gap-2">{t("asOf")}
            <input className={control} type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} />
          </label>
          {trial.isError && <p role="alert">{t("requestFailed")}</p>}
          <div className="mt-4 overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead><tr><th>{t("ledgerAccount")}</th><th>{t("debit")}</th><th>{t("credit")}</th></tr></thead>
              <tbody>{trial.data?.results.map((row) => (
                <tr key={row.account_code} className="border-t border-border">
                  <td className="py-2">{row.account_code} · {row.account_name}</td>
                  <td className="py-2 tabular-nums">{money(row.debit_total, i18n.language)}</td>
                  <td className="py-2 tabular-nums">{money(row.credit_total, i18n.language)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </>
      )}

      {view === "ledger" && (
        <>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="grid gap-2">{t("start")}<input className={control} type="date" value={start} onChange={(event) => setStart(event.target.value)} /></label>
            <label className="grid gap-2">{t("end")}<input className={control} type="date" value={end} onChange={(event) => setEnd(event.target.value)} /></label>
          </div>
          <div className="my-4 flex flex-wrap items-end gap-3">
            <label className="grid gap-2">{t("exportFormat")}
              <select className={control} value={format} onChange={(event) => setFormat(event.target.value as "csv" | "xml")}>
                <option value="csv">CSV</option><option value="xml">Tally XML</option>
              </select>
            </label>
            <button type="button" className={action} disabled={!download || start > end} onClick={() => void exportTally()}>{t("exportTally")}</button>
          </div>
          {exportError && <p role="alert">{t("requestFailed")}</p>}
          {ledger.isError && <p role="alert">{t("requestFailed")}</p>}
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead><tr><th>{t("day")}</th><th>{t("ledgerAccount")}</th><th>{t("debit")}</th><th>{t("credit")}</th></tr></thead>
              <tbody>{ledger.data?.results.map((row) => (
                <tr key={row.id} className="border-t border-border">
                  <td className="py-2">{row.date}</td>
                  <td className="py-2">{row.account_code} · {row.account_name}</td>
                  <td className="py-2 tabular-nums">{money(row.debit, i18n.language)}</td>
                  <td className="py-2 tabular-nums">{money(row.credit, i18n.language)}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        </>
      )}

      {view === "emi" && (
        <>
          <form className="my-4 grid gap-3 sm:grid-cols-2" onSubmit={submitPlan}>
            <label className="grid gap-2 sm:col-span-2">{t("invoiceId")}
              <input className={control} required value={invoiceId} onChange={(event) => setInvoiceId(event.target.value)} />
            </label>
            {[1, 2, 3].map((number) => (
              <label key={number} className="grid gap-2">{t("emiDueDate", { number })}
                <input className={control} type="date" name={`due${number}`} required />
              </label>
            ))}
            <label className="grid gap-2">{t("graceDays")}<input className={control} type="number" name="grace_days" min="0" max="365" required /></label>
            <label className="grid gap-2">{t("reminderDays")}<input className={control} type="number" name="reminder_days_before" min="0" max="365" required /></label>
            <button className={action} disabled={createPlan.isPending}>{t("createEmiPlan")}</button>
          </form>
          {createPlan.isError && <p role="alert">{t("requestFailed")}</p>}
          {plans.isError && <p role="alert">{t("requestFailed")}</p>}
          <ul className="divide-y divide-border">
            {plans.data?.results.map((plan) => (
              <li key={plan.id} className="py-3">
                <p>{t("invoiceId")}: {plan.invoice_id} · {t("balance")}: <span className="tabular-nums">{money(plan.balance, i18n.language)}</span> · {t(`emi_${plan.status}`)}</p>
                <ul className="ml-4 list-disc">
                  {plan.installments.map((installment) => (
                    <li key={installment.id}>{installment.due_on} · <span className="tabular-nums">{money(installment.amount, i18n.language)}</span></li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </>
      )}
    </section>
  );
}
