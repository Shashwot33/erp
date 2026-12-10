import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

type Row = {
  id: string; first_name: string; last_name: string; student_number: string; body: string; late: boolean;
  attachment_name?: string | null; attachment_status?: string | null;
};

export function TeacherSubmissions({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState("");
  const path = "school/portal/teacher/homework/";
  const homework = useQuery({
    queryKey: ["teacher-homework"],
    queryFn: () => request<{ id: string; title: string; subject: string; due_on: string }[]>(path),
    retry: false,
  });
  const submissions = useQuery({
    queryKey: ["teacher-submissions", selected],
    queryFn: () => request<Row[]>(`${path}${selected}/submissions/`),
    enabled: Boolean(selected),
    retry: false,
  });
  const attachment = useMutation({
    mutationFn: async ({ homeworkId, submissionId }: { homeworkId: string; submissionId: string }) => {
      const file = await request<{ url: string }>(`${path}${homeworkId}/submissions/${submissionId}/attachment/`, {});
      return { ...file, homeworkId, submissionId };
    },
  });
  return <section className="mt-6 grid gap-2 border-t border-border pt-4">
    <label className="grid gap-2">{t("homeworkSubmissions")}
      <select className={control} value={selected} onChange={(event) => setSelected(event.target.value)}>
        <option value="">{t("selectHomework")}</option>
        {homework.data?.map((row) => <option key={row.id} value={row.id}>{row.title} · {row.subject} · {row.due_on}</option>)}
      </select>
    </label>
    {submissions.data?.length === 0 && <p>{t("emptyRecords")}</p>}
    <ul>{submissions.data?.map((row) => <li key={row.id} className="border-b border-border py-2">
      <p>{row.first_name} {row.last_name} · {row.student_number}{row.late && ` · ${t("homeworkLate")}`}</p>
      {row.body && <p className="whitespace-pre-wrap break-words">{row.body}</p>}
      {row.attachment_name && (
        row.attachment_status !== "clean"
          ? <p>{t(row.attachment_status === "rejected" ? "homeworkFileRejected" : "homeworkFilePending")}</p>
          : attachment.data?.homeworkId === selected && attachment.data.submissionId === row.id
            ? <a className="underline" href={attachment.data.url} target="_blank" rel="noreferrer">{row.attachment_name}</a>
            : <button type="button" className={control} disabled={attachment.isPending}
                onClick={() => attachment.mutate({ homeworkId: selected, submissionId: row.id })}>
                {t("homeworkOpenAnswerFile", { name: row.attachment_name })}
              </button>
      )}
    </li>)}</ul>
    {(homework.isError || submissions.isError || attachment.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
