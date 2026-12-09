import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

type Topup = { id: string; tokens: string; cash_paisa: string; created_at: string };
type Wallet = { enabled: boolean; balance_tokens: string; topups: Topup[] };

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
  return <section className="panel">
    <h2>{t("wallet")}</h2>
    {wallet.isPending && <p role="status">{t("loading")}</p>}
    {wallet.isError && <p role="alert">{t("requestFailed")}</p>}
    {wallet.data && !wallet.data.enabled && <p>{t("walletUnavailable")}</p>}
    {wallet.data?.enabled && <>
      <p>{t("walletBalance", { tokens: tokens.format(BigInt(wallet.data.balance_tokens)) })}</p>
      <h3>{t("walletCashTopups")}</h3>
      {wallet.data.topups.length === 0 && <p>{t("empty")}</p>}
      <ul>{wallet.data.topups.map((row) => {
        const paisa = BigInt(row.cash_paisa);
        return <li key={row.id}>
          <time dateTime={row.created_at}>{dates.format(new Date(row.created_at))}</time>
          {" · "}{t("walletBalance", { tokens: tokens.format(BigInt(row.tokens)) })}
          {` · Rs. ${tokens.format(paisa / 100n)}.${fraction.format(paisa % 100n)}`}
        </li>;
      })}</ul>
    </>}
  </section>;
}
