import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import type { Account } from "./api";
import type { RequestApi } from "./session";

export function HomeworkSubmission({ homework, path, account, request }: {
  homework: { id: string; can_submit: boolean; can_submit_file?: boolean; submitted_at: string | null; submitted_late: boolean | null };
  path: string;
  account: Account;
  request: RequestApi;
}) {
  const { t } = useTranslation();
  const query = useQueryClient();
  const [problem, setProblem] = useState("");
  const submit = useMutation({
    mutationFn: (data: { body: string } | FormData) => request(`${path}homework/${homework.id}/submission/`, data),
    onSuccess: () => query.invalidateQueries({ queryKey: [account.namespace, `${path}homework/`] }),
  });
  if (homework.submitted_at) return <p>{t(homework.submitted_late ? "homeworkSubmittedLate" : "homeworkSubmitted")}</p>;
  if (!homework.can_submit) return null;
  return <form onSubmit={(event) => {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const body = String(data.get("body")).trim();
    const selected = data.get("attachment");
    const file = selected instanceof File && selected.name ? selected : null;
    setProblem("");
    if (file && (file.size === 0 || file.size > 20 * 1024 * 1024)) {
      setProblem("homeworkFileSize");
      return;
    }
    if (file) {
      data.set("body", body);
      submit.mutate(data);
    } else if (body) submit.mutate({ body });
    else setProblem("homeworkAnswerRequired");
  }}>
    <label>{t("homeworkAnswer")}<textarea name="body" required={!homework.can_submit_file} maxLength={10000} /></label>
    {homework.can_submit_file && <label>{t("homeworkAnswerFile")}
      <input type="file" name="attachment" accept="application/pdf,image/png,image/jpeg" />
    </label>}
    <button disabled={submit.isPending || submit.isSuccess}>{t("submitHomework")}</button>
    {submit.isError && <p role="alert">{t("requestFailed")}</p>}
    {problem && <p role="alert">{t(problem)}</p>}
  </form>;
}
