import { DailyLimitForm } from "@sansar/ui";
import { useMutation } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

export function WalletCardControls({ student, request, canSetLimit, canSetCredit }: {
  student: string; request: RequestApi; canSetLimit?: boolean; canSetCredit?: boolean;
}) {
  const { t, i18n } = useTranslation();
  const path = `students/${student}/wallet/cards/`;
  const tokens = new Intl.NumberFormat(i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN");
  const format = (amount: string) => tokens.format(BigInt(amount));
  const issue = useMutation({ mutationFn: () => request<{ id: string }>(path, {}) });
  const block = useMutation({
    mutationFn: (id: string) => request(`${path}${id}/block/`, {}),
    onSuccess: () => issue.reset(),
  });
  return <section className="grid gap-2">
    <h3 className="font-semibold">{t("studentWalletCard")}</h3>
    <button type="button" className={control} disabled={issue.isPending || block.isPending}
      onClick={() => { block.reset(); issue.mutate(); }}>{t("openWalletCard")}</button>
    {issue.data && <>
      <code className="break-all">{issue.data.id}</code>
      <button type="button" className={control} disabled={block.isPending}
        onClick={() => {
          if (issue.data && window.confirm(t("confirmBlockWalletCard"))) block.mutate(issue.data.id);
        }}>{t("blockWalletCard")}</button>
    </>}
    {block.isSuccess && <p role="status">{t("walletCardBlocked")}</p>}
    {(issue.isError || block.isError) && <p role="alert">{t("requestFailed")}</p>}
    {canSetLimit && <DailyLimitForm
      path={`students/${student}/wallet/daily-limit/`} request={request} control={control}
      format={format}
      labels={{
        heading: t("dailyLimitHeading"), limit: t("schoolDailyLimit"), help: t("dailyLimitHelp"),
        effective: t("effectiveDailyLimit"), unlimited: t("noDailyLimit"), loading: t("loading"),
        save: t("save"), saved: t("saved"), error: t("requestFailed"),
      }}
    />}
    {canSetCredit && <DailyLimitForm
      path={`students/${student}/wallet/credit-limit/`} request={request} control={control} format={format}
      labels={{
        heading: t("creditApprovalHeading"), limit: t("schoolCreditLimit"), help: t("schoolCreditHelp"),
        effective: t("approvedCreditLimit"), unlimited: t("noDailyLimit"), loading: t("loading"),
        save: t("save"), saved: t("saved"), error: t("requestFailed"),
      }}
    />}
  </section>;
}
