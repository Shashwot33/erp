import { DailyLimitForm } from "@sansar/ui";
import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";
import { WalletStatement } from "./WalletStatement";

type Topup = { id: string; tokens: string; cash_paisa: string; created_at: string };
type Wallet = {
  enabled: boolean; balance_tokens: string; outstanding_credit_tokens?: string; outstanding_credit_paisa?: string; topups: Topup[];
  can_edit_daily_limit?: boolean; can_edit_credit_limit?: boolean;
};

type CreditInvoice = {
  invoice_id?: string; payment_providers?: string[];
  number: string; issued_on: string; due_on: string; total_paisa: string; paid_paisa: string; due_paisa: string;
  lines: { item: string; quantity: number; service_day: string; unit_price_paisa: string; prepaid_paisa: string; total_paisa: string }[];
};

export function WalletPanel({ path, account, request }: {
  path: string;
  account: Account;
  request: RequestApi;
}) {
  const { t, i18n } = useTranslation();
  const route = `${path}wallet/`;
  const wallet = useQuery({
    queryKey: [account.namespace, route],
    queryFn: () => request<Wallet>(route),
    retry: false,
  });
  const creditInvoices = useQuery({
    queryKey: [account.namespace, route, "credit-invoices"],
    queryFn: () => request<CreditInvoice[]>(`${route}credit-invoices/`),
    enabled: Boolean(wallet.data),
    retry: false,
  });
  const payCredit = useMutation({
    mutationFn: ({ invoice, provider }: { invoice: string; provider: string }) => request<{
      url: string; form_fields: Record<string, string>;
    }>(`${route}credit-invoices/${invoice}/checkout/`, { provider }),
    onSuccess: (checkout) => {
      if (Object.keys(checkout.form_fields).length === 0) {
        location.assign(checkout.url);
        return;
      }
      const form = document.createElement("form");
      form.method = "POST";
      form.action = checkout.url;
      for (const [name, value] of Object.entries(checkout.form_fields)) {
        const input = document.createElement("input");
        input.type = "hidden";
        input.name = name;
        input.value = value;
        form.append(input);
      }
      document.body.append(form);
      form.submit();
    },
  });
  const locale = i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN";
  const tokens = new Intl.NumberFormat(locale);
  const fraction = new Intl.NumberFormat(locale, { minimumIntegerDigits: 2 });
  const dates = new Intl.DateTimeFormat(locale, { dateStyle: "medium", timeZone: "Asia/Kathmandu" });
  function money(value: string) {
    const paisa = BigInt(value);
    return `Rs. ${tokens.format(paisa / 100n)}.${fraction.format(paisa % 100n)}`;
  }
  return <section className="panel">
    <h2>{t("wallet")}</h2>
    {wallet.isPending && <p role="status">{t("loading")}</p>}
    {wallet.isError && <p role="alert">{t("requestFailed")}</p>}
    {wallet.data && !wallet.data.enabled && <p>{t("walletUnavailable")}</p>}
    {wallet.data?.enabled && <>
      <p>{t("walletBalance", { tokens: tokens.format(BigInt(wallet.data.balance_tokens)) })}</p>
      {wallet.data.outstanding_credit_tokens && wallet.data.outstanding_credit_tokens !== "0" && <p>
        {wallet.data.outstanding_credit_paisa
          ? t("walletOutstandingAmount", { amount: money(wallet.data.outstanding_credit_paisa) })
          : t("walletOutstandingCredit", { tokens: tokens.format(BigInt(wallet.data.outstanding_credit_tokens)) })}
      </p>}
      {wallet.data.can_edit_daily_limit && <DailyLimitForm
        key={path} path={`${path}wallet/daily-limit/`} request={request}
        format={(amount) => tokens.format(BigInt(amount))}
        labels={{
          heading: t("dailyLimitHeading"), limit: t("guardianDailyLimit"), help: t("dailyLimitHelp"),
          effective: t("effectiveDailyLimit"), unlimited: t("noDailyLimit"), loading: t("loading"),
          save: t("save"), saved: t("saved"), error: t("requestFailed"),
        }}
      />}
      {wallet.data.can_edit_credit_limit && <DailyLimitForm
        key={`credit:${path}`} path={`${path}wallet/credit-limit/`} request={request}
        format={(amount) => tokens.format(BigInt(amount))}
        labels={{
          heading: t("creditApprovalHeading"), limit: t("guardianCreditLimit"), help: t("guardianCreditHelp"),
          effective: t("approvedCreditLimit"), ceiling: t("schoolCreditCeiling"),
          unlimited: t("noDailyLimit"), loading: t("loading"), save: t("save"), saved: t("saved"),
          error: t("requestFailed"),
        }}
      />}
      <h3>{t("walletCashTopups")}</h3>
      {wallet.data.topups.length === 0 && <p>{t("empty")}</p>}
      <ul>{wallet.data.topups.map((row) => {
        return <li key={row.id}>
          <time dateTime={row.created_at}>{dates.format(new Date(row.created_at))}</time>
          {" · "}{t("walletBalance", { tokens: tokens.format(BigInt(row.tokens)) })}
          {` · ${money(row.cash_paisa)}`}
        </li>;
      })}</ul>
      <WalletStatement path={path} account={account} request={request} money={money} />
    </>}
    {!!creditInvoices.data?.length && <section className="spaced">
      <h3>{t("walletCreditInvoices")}</h3>
      {creditInvoices.data.map((invoice) => <article key={invoice.number}>
        <h4>{invoice.number} · <time dateTime={invoice.issued_on}>{invoice.issued_on}</time></h4>
        <p>{t("monthlyFeeTotals", { total: money(invoice.total_paisa), paid: money(invoice.paid_paisa), due: money(invoice.due_paisa) })}</p>
        <p>{t("creditInvoiceDueOn", { date: invoice.due_on })}</p>
        {invoice.due_paisa !== "0" && invoice.payment_providers?.map((provider) => (
          <button type="button" key={provider} disabled={payCredit.isPending}
            onClick={() => { if (invoice.invoice_id) payCredit.mutate({ invoice: invoice.invoice_id, provider }); }}>
            {t(`payCredit_${provider}`)}
          </button>
        ))}
        <ul>{invoice.lines.map((line, index) => <li key={index}>
          <time dateTime={line.service_day}>{line.service_day}</time> · {line.item} · {
            t("walletStatementLine", { count: line.quantity, price: money(line.unit_price_paisa), total: money(line.total_paisa) })
          } · {t("monthlyCreditSplit", { prepaid: money(line.prepaid_paisa), credit: money(line.total_paisa) })}
        </li>)}</ul>
      </article>)}
      {payCredit.isError && <p role="alert" className="error">{t("creditCheckoutFailed")}</p>}
    </section>}
  </section>;
}
