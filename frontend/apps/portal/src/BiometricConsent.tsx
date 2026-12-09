import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

type Consent = { available: boolean; granted: boolean };

export function BiometricConsent({ path, account, request }: { path: string; account: Account; request: RequestApi }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const route = `${path}biometric-consent/`;
  const key = [account.namespace, route];
  const consent = useQuery({ queryKey: key, queryFn: () => request<Consent>(route), retry: false });
  const change = useMutation({
    mutationFn: (granted: boolean) => request<Consent>(route, { granted }),
    onSuccess: (data) => client.setQueryData(key, data),
  });
  return <section className="panel">
    <h2>{t("biometricConsent")}</h2>
    {consent.isPending && <p role="status">{t("loading")}</p>}
    {(consent.isError || change.isError) && <p role="alert">{t("requestFailed")}</p>}
    {consent.data && !consent.data.available && <p>{t("biometricUnavailable")}</p>}
    {consent.data?.available && <>
      <p>{t(consent.data.granted ? "biometricGranted" : "biometricNotGranted")}</p>
      <button type="button" disabled={change.isPending} onClick={() => change.mutate(!consent.data?.granted)}>
        {t(consent.data.granted ? "biometricWithdraw" : "biometricGrant")}
      </button>
    </>}
  </section>;
}
