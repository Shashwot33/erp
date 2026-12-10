import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

type Statement = {
  month_bs: string;
  starts_on: string;
  ends_before: string;
  total_paisa: string;
  lines: { date: string; shop: string; item: string; quantity: number; unit_price_paisa: string; total_paisa: string }[];
  credit_total_paisa?: string;
  credit_lines?: {
    date: string; shop: string; item: string; quantity: number; unit_price_paisa: string;
    total_paisa: string; credit_paisa: string; prepaid_paisa: string;
  }[];
  invoices?: {
    number: string; issued_on: string; total_paisa: string; paid_paisa: string; due_paisa: string;
    lines: { item: string; quantity: number; unit_price_paisa: string; discount_paisa: string; tax_paisa: string; total_paisa: string }[];
  }[];
};

export function WalletStatement({ path, account, request, money }: {
  path: string;
  account: Account;
  request: RequestApi;
  money: (paisa: string) => string;
}) {
  const { t } = useTranslation();
  const [day, setDay] = useState("");
  const route = `${path}wallet/statement/${day ? `?date=${encodeURIComponent(day)}` : ""}`;
  const statement = useQuery({
    queryKey: [account.namespace, route],
    queryFn: () => request<Statement>(route),
    retry: false,
  });
  return <section className="spaced">
    <h3>{t("walletStatement")}</h3>
    <label>{t("walletStatementDate")}<input type="date" value={day} onChange={(event) => setDay(event.currentTarget.value)} /></label>
    {statement.isPending && <p role="status">{t("loading")}</p>}
    {statement.isError && <p role="alert">{t("requestFailed")}</p>}
    {statement.data && <>
      <h4>{t("monthlyFeeInvoices")}</h4>
      {statement.data.invoices?.length ? statement.data.invoices.map((invoice) => <article key={invoice.number}>
        <p><strong>{invoice.number}</strong>{" · "}<time dateTime={invoice.issued_on}>{invoice.issued_on}</time></p>
        <p>{t("monthlyFeeTotals", { total: money(invoice.total_paisa), paid: money(invoice.paid_paisa), due: money(invoice.due_paisa) })}</p>
        <ul>{invoice.lines.map((line, index) => <li key={index}>
          {line.item}{" · "}
          {t("monthlyFeeLine", {
            count: line.quantity, price: money(line.unit_price_paisa), discount: money(line.discount_paisa),
            tax: money(line.tax_paisa), total: money(line.total_paisa),
          })}
        </li>)}</ul>
      </article>) : <p>{t("empty")}</p>}
      <h4>{t("monthlyPrepaidPurchases")}</h4>
      <p>{t("walletStatementTotal", { month: statement.data.month_bs, amount: money(statement.data.total_paisa) })}</p>
      {statement.data.lines.length === 0 && <p>{t("empty")}</p>}
      <ul>{statement.data.lines.map((line, index) => <li key={index}>
        <time dateTime={line.date}>{line.date}</time>
        {" · "}{line.shop}{" · "}{line.item}{" · "}
        {t("walletStatementLine", { count: line.quantity, price: money(line.unit_price_paisa), total: money(line.total_paisa) })}
      </li>)}</ul>
      {!!statement.data.credit_lines?.length && <>
        <h4>{t("monthlyCreditPurchases", { amount: money(statement.data.credit_total_paisa ?? "0") })}</h4>
        <ul>{statement.data.credit_lines.map((line, index) => <li key={index}>
          <time dateTime={line.date}>{line.date}</time> · {line.shop} · {line.item} · {
            t("walletStatementLine", { count: line.quantity, price: money(line.unit_price_paisa), total: money(line.total_paisa) })
          } · {t("monthlyCreditSplit", { credit: money(line.credit_paisa), prepaid: money(line.prepaid_paisa) })}
        </li>)}</ul>
      </>}
    </>}
  </section>;
}
