import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useSyncExternalStore } from "react";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

function subscribe(listener: () => void) {
  window.addEventListener("popstate", listener);
  return () => window.removeEventListener("popstate", listener);
}

export function CreditPaymentReturn({ account, request }: { account: Account; request: RequestApi }) {
  const { t } = useTranslation();
  const cache = useQueryClient();
  const path = useSyncExternalStore(subscribe, () => location.pathname);
  const checkout = /^\/family\/wallet\/payment\/([a-f\d]{8}(?:-[a-f\d]{4}){3}-[a-f\d]{12})\/?$/i.exec(path)?.[1];
  const confirmation = useQuery({
    queryKey: ["confirm-wallet-credit", account.namespace, checkout],
    queryFn: () => request<{ status: "pending" | "paid" | "closed" }>(
      `school/portal/wallet/credit-checkouts/${checkout}/confirm/`, {},
    ),
    enabled: Boolean(checkout),
    retry: false,
    refetchInterval: (query) => query.state.data?.status === "pending" && query.state.dataUpdateCount < 20 ? 30000 : false,
  });
  const status = confirmation.data?.status;
  useEffect(() => {
    if (checkout && location.search) history.replaceState(null, "", path);
  }, [checkout, path]);
  useEffect(() => {
    if (status === "paid") void cache.invalidateQueries({ queryKey: [account.namespace] });
  }, [account.namespace, cache, status]);
  if (!checkout) return null;
  return <section className="panel">
    <p role={confirmation.isError ? "alert" : "status"}>
      {t(confirmation.isError ? "creditCheckoutFailed" : `creditPayment_${status ?? "pending"}`)}
    </p>
    {(confirmation.isError || status === "pending") && <button type="button" disabled={confirmation.isFetching}
      onClick={() => void confirmation.refetch()}>{t("creditPaymentCheck")}</button>}
  </section>;
}
