import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

type Scope = { year_id: string; section_id: string; year: string; section: string };
type Mark = { id: string; first_name: string; last_name: string; status: string };
type Bill = {
  id: string; customer_id: string; invoice_id: string; number: string; student: string;
  surname: string; due_on: string; due: number;
};
type Page<T> = { results: T[] };
type Method = { id: string; label: string; kind: string };
const statuses = ["present", "absent", "late", "leave"] as const;

function Roster({ request, scope, day, period }: { request: RequestApi; scope: Scope; day: string; period: string }) {
  const { t } = useTranslation();
  const [changes, setChanges] = useState<Record<string, string>>({});
  const cache = useQueryClient();
  const body = { year_id: scope.year_id, section_id: scope.section_id, day, period };
  const key = ["school", "roster", body];
  const roster = useQuery({
    queryKey: key, queryFn: () => request<Mark[]>("school/attendance/roster/", body), retry: false,
  });
  const save = useMutation({
    mutationFn: () => request("school/attendance/mark/", {
      ...body, marks: Object.entries(changes).map(([enrollment_id, status]) => ({ enrollment_id, status })),
    }),
    onSuccess: () => { setChanges({}); void cache.invalidateQueries({ queryKey: key }); },
  });
  return <>
    {roster.isError && <p role="alert">{t("requestFailed")}</p>}
    <ul className="my-4 grid gap-2">
      {roster.data?.map((student) => (
        <li key={student.id} className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border p-3">
          <span>{student.first_name} {student.last_name}</span>
          <select className={control} aria-label={`${t("attendance")} ${student.first_name} ${student.last_name}`}
            value={changes[student.id] ?? student.status}
            onChange={(event) => setChanges((previous) => ({ ...previous, [student.id]: event.target.value }))}>
            <option value="" disabled>{t("unmarked")}</option>
            {statuses.map((status) => <option key={status} value={status}>{t(`attendance_${status}`)}</option>)}
          </select>
        </li>
      ))}
    </ul>
    <button className={action} disabled={!Object.keys(changes).length || save.isPending} onClick={() => save.mutate()}>{t("save")}</button>
    {save.isSuccess && <p role="status">{t("saved")}</p>}
    {save.isError && <p role="alert">{t("requestFailed")}</p>}
  </>;
}

export function AttendanceBoard({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [section, setSection] = useState("");
  const [period, setPeriod] = useState("");
  const [day, setDay] = useState(new Intl.DateTimeFormat("sv-SE", { timeZone: "Asia/Kathmandu" }).format(new Date()));
  const scopes = useQuery({
    queryKey: ["school", "attendance-scopes"], queryFn: () => request<Scope[]>("school/attendance/scopes/"), retry: false,
  });
  const active = scopes.data?.find((scope) => scope.section_id === section);
  return (
    <section className="rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("attendance")}</h2>
      <div className="mt-4 grid gap-3 sm:grid-cols-3">
        <label className="grid gap-2">{t("section")}
          <select className={control} value={section} onChange={(event) => setSection(event.target.value)}>
            <option value="">{t("section")}</option>
            {scopes.data?.map((item) => <option key={item.section_id} value={item.section_id}>{item.section}</option>)}
          </select>
        </label>
        <label className="grid gap-2">{t("day")}<input type="date" className={control} value={day} onChange={(event) => setDay(event.target.value)} /></label>
        <label className="grid gap-2">{t("period")}<input className={control} maxLength={40} value={period} onChange={(event) => setPeriod(event.target.value)} placeholder={t("daily")} /></label>
      </div>
      {scopes.isError && <p className="mt-3" role="alert">{t("requestFailed")}</p>}
      {active && day && <Roster key={`${active.section_id}:${day}:${period}`} request={request} scope={active} day={day} period={period} />}
    </section>
  );
}

function parsePaisa(value: string): number {
  if (!/^\d{1,12}(\.\d{1,2})?$/.test(value)) throw new Error("Invalid amount");
  const [whole, fraction = ""] = value.split(".");
  return Number(whole) * 100 + Number(fraction.padEnd(2, "0"));
}

export function CollectionCounter({ request }: { request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const cache = useQueryClient();
  const [term, setTerm] = useState("");
  const [bill, setBill] = useState<Bill | null>(null);
  const [receipt, setReceipt] = useState<{ id: string; receipt_number: string } | null>(null);
  const [pdf, setPdf] = useState(false);
  const paymentRequest = useRef({ signature: "", key: "" });
  const bills = useQuery({
    queryKey: ["school", "due-bills", term],
    queryFn: () => request<Page<Bill>>(`school/fees/bills/?q=${encodeURIComponent(term)}`),
    retry: false,
  });
  const methods = useQuery({
    queryKey: ["school", "methods"], queryFn: () => request<Page<Method>>("school/fees/methods/"), retry: false,
  });
  const pay = useMutation({
    mutationFn: ({ amount, method_id }: { amount: string; method_id: string }) => {
      if (!bill) throw new Error("Missing invoice");
      const paisa = parsePaisa(amount);
      const body = {
        customer_id: bill.customer_id, method_id, amount: paisa,
        allocations: [{ invoice_id: bill.invoice_id, amount: paisa }],
      };
      const signature = JSON.stringify(body);
      if (signature !== paymentRequest.current.signature) {
        paymentRequest.current = { signature, key: crypto.randomUUID() };
      }
      return request<{ id: string; receipt_number: string }>("finance/payments/", body, "POST", {
        "Idempotency-Key": paymentRequest.current.key,
      });
    },
    onSuccess: (result) => {
      setBill(null); setReceipt(result); setPdf(false);
      paymentRequest.current = { signature: "", key: "" };
      void cache.invalidateQueries({ queryKey: ["school", "due-bills"] });
    },
  });
  const receiptPdf = useQuery({
    queryKey: ["receipt", receipt?.id, i18n.language],
    queryFn: async () => (await request<{ url: string } | undefined>(
      `finance/payments/${receipt?.id}/pdf/`, { language: i18n.language },
    )) ?? null,
    enabled: pdf && Boolean(receipt),
    refetchInterval: (query) => query.state.data === null ? 2000 : false,
    retry: false,
  });
  return (
    <section className="rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("collectionCounter")}</h2>
      <input className={`${control} my-4`} aria-label={t("searchPeople")} placeholder={t("searchPeople")} value={term} onChange={(event) => setTerm(event.target.value)} />
      {bills.isError && <p role="alert">{t("requestFailed")}</p>}
      <ul className="divide-y divide-border">
        {bills.data?.results.map((row) => (
          <li key={row.id} className="flex flex-wrap justify-between gap-2 py-3">
            <button className="text-primary underline" onClick={() => setBill(row)}>{row.student} {row.surname} · {row.number}</button>
            <span>{new Intl.NumberFormat(i18n.language, { style: "currency", currency: "NPR" }).format(row.due / 100)}</span>
          </li>
        ))}
      </ul>
      {bill && (
        <form className="my-5 flex flex-wrap items-end gap-3" onSubmit={(event: FormEvent<HTMLFormElement>) => {
          event.preventDefault();
          const values = new FormData(event.currentTarget);
          pay.mutate({ amount: String(values.get("amount")), method_id: String(values.get("method")) });
        }}>
          <label className="grid gap-2">{t("amountNpr")}<input name="amount" className={control} inputMode="decimal" required defaultValue={(bill.due / 100).toFixed(2)} key={bill.id} /></label>
          <label className="grid gap-2">{t("paymentMethod")}<select name="method" className={control} required>
            {methods.data?.results.map((method) => <option key={method.id} value={method.id}>{method.label}</option>)}
          </select></label>
          <button className={action} disabled={pay.isPending}>{t("takePayment")}</button>
        </form>
      )}
      {pay.isError && <p role="alert">{t("requestFailed")}</p>}
      {receipt && (
        <div className="my-4 flex flex-wrap items-center gap-3">
          <span>{receipt.receipt_number}</span>
          {receiptPdf.data?.url
            ? <a className={action} href={receiptPdf.data.url} target="_blank" rel="noreferrer">{t("printReceipt")}</a>
            : <button className={control} onClick={() => setPdf(true)} disabled={pdf}>{t(pdf ? "loading" : "printReceipt")}</button>}
          {receiptPdf.isError && <p role="alert">{t("requestFailed")}</p>}
        </div>
      )}
    </section>
  );
}
