import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

type Choices = { sms: boolean; email: boolean };
const path = "school/portal/notification-preferences/";

export function NotificationPreferences({ account, request }: { account: Account; request: RequestApi }) {
  const { t } = useTranslation();
  const queryClient = useQueryClient();
  const key = [account.namespace, path];
  const settings = useQuery({ queryKey: key, queryFn: () => request<Choices>(path), retry: false });
  const save = useMutation({
    mutationFn: (choices: Choices) => request<Choices>(path, choices),
    onSuccess: (choices) => queryClient.setQueryData(key, choices),
  });
  return (
    <section className="panel">
      <h2>{t("notificationPreferences")}</h2>
      <p>{t("notificationPreferencesHelp")}</p>
      {settings.isPending && <p role="status">{t("loading")}</p>}
      {settings.data && (
        <div className="stack">
          {(["sms", "email"] as const).map((channel) => (
            <label className="row" key={channel}>
              <input type="checkbox" checked={settings.data[channel]} disabled={save.isPending}
                onChange={(event) => {
                  if (settings.data) save.mutate({ ...settings.data, [channel]: event.currentTarget.checked });
                }} />
              {t(`notificationChannel_${channel}`)}
            </label>
          ))}
        </div>
      )}
      {(settings.isError || save.isError) && <p role="alert" className="error">{t("requestFailed")}</p>}
      {save.isSuccess && <p role="status">{t("notificationPreferencesSaved")}</p>}
    </section>
  );
}
