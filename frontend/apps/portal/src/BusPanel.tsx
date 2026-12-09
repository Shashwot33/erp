import { useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

type BusStatus = {
  bus: string | null;
  stop: string | null;
  active: boolean;
  seen_at: string | null;
  latitude: string | null;
  longitude: string | null;
};

export function BusPanel({ path, account, request }: { path: string; account: Account; request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const route = `${path}bus/`;
  const status = useQuery({
    queryKey: [account.namespace, route],
    queryFn: () => request<BusStatus>(route),
    refetchInterval: 15000,
    retry: false,
  });
  const data = status.data;
  const seen = data?.seen_at ? new Date(data.seen_at) : null;
  const stale = seen !== null && Date.now() - seen.getTime() > 120000;
  const formatted = new Intl.DateTimeFormat(i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-NP", {
    dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kathmandu",
  });
  return <section className="panel">
    <h2>{t("busTracker")}</h2>
    {status.isPending && <p role="status">{t("loading")}</p>}
    {status.isError && <p role="alert">{t("requestFailed")}</p>}
    {data && !data.bus && <p>{t("busUnassigned")}</p>}
    {data?.bus && <>
      <h3>{data.bus}</h3>
      {data.stop && <p>{t("busStop", { stop: data.stop })}</p>}
      {!data.active && <p>{t("busNoTrip")}</p>}
      {data.active && !seen && <p>{t("busAwaitingPosition")}</p>}
      {data.active && seen && <>
        <p>{t(stale ? "busPositionStale" : "busLastPosition", { time: formatted.format(seen) })}</p>
        <p className="tabular-nums">{data.latitude}, {data.longitude}</p>
      </>}
    </>}
  </section>;
}
