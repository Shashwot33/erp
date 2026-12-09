import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

export function HomeworkSubmission({ homework, path, account, request }: {
  homework: { id: string; can_submit: boolean; submitted_at: string | null; submitted_late: boolean | null };
  path: string;
  account: Account;
  request: RequestApi;
}) {
  const { t } = useTranslation();
  const query = useQueryClient();
  const submit = useMutation({
    mutationFn: (body: string) => request(`${path}homework/${homework.id}/submission/`, { body }),
    onSuccess: () => query.invalidateQueries({ queryKey: [account.namespace, `${path}homework/`] }),
  });
  if (homework.submitted_at) return <p>{t(homework.submitted_late ? "homeworkSubmittedLate" : "homeworkSubmitted")}</p>;
  if (!homework.can_submit) return null;
  return <form onSubmit={(event) => {
    event.preventDefault();
    const body = String(new FormData(event.currentTarget).get("body")).trim();
    if (body) submit.mutate(body);
  }}>
    <label>{t("homeworkAnswer")}<textarea name="body" required maxLength={10000} /></label>
    <button disabled={submit.isPending || submit.isSuccess}>{t("submitHomework")}</button>
    {submit.isError && <p role="alert">{t("requestFailed")}</p>}
  </form>;
}
