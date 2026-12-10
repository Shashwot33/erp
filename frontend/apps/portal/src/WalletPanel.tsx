import { DailyLimitForm } from "@sansar/ui";
import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";
import { WalletStatement } from "./WalletStatement";

type Topup = { id: string; tokens: string; cash_paisa: string; created_at: string };
type Wallet = {
  enabled: boolean; balance_tokens: string; outstanding_credit_tokens?: string; topups: Topup[];
  can_edit_daily_limit?: boolean; can_edit_credit_limit?: boolean;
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
      {wallet.data.outstanding_credit_tokens && wallet.data.outstanding_credit_tokens !== "0" && (
        <p>{t("walletOutstandingCredit", { tokens: tokens.format(BigInt(wallet.data.outstanding_credit_tokens)) })}</p>
      )}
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
  </section>;
}
