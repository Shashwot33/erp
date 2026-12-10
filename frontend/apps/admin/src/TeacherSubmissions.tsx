import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

type Row = {
  id: string; first_name: string; last_name: string; student_number: string; body: string; late: boolean;
  attachment_name?: string | null; attachment_status?: string | null;
  paper_received_on?: string | null; marks?: string | null; max_marks?: string | null;
  feedback?: string; reviewed_at?: string | null; version?: number;
};

type Pupil = { id: string; number: string; first_name: string; last_name: string };
const path = "school/portal/teacher/homework/";

function ReviewForm({ row, homeworkId, request }: { row: Row; homeworkId: string; request: RequestApi }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const review = useMutation({
    mutationFn: (data: FormData) => request(`${path}${homeworkId}/submissions/${row.id}/review/`, {
      marks: data.get("marks"), max_marks: data.get("max_marks"), feedback: data.get("feedback"),
      version: row.version,
    }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["teacher-submissions", homeworkId] }),
  });
  return <form key={row.version} className="mt-2 grid gap-2" onSubmit={(event) => {
    event.preventDefault();
    review.mutate(new FormData(event.currentTarget));
  }}>
    <div className="flex flex-wrap gap-2">
      <label className="grid gap-1">{t("homeworkMarks")}
        <input className={control} name="marks" type="number" min="0" max="99999.99" step=".01" required defaultValue={row.marks ?? ""} />
      </label>
      <label className="grid gap-1">{t("homeworkMaxMarks")}
        <input className={control} name="max_marks" type="number" min=".01" max="99999.99" step=".01" required defaultValue={row.max_marks ?? ""} />
      </label>
    </div>
    <label className="grid gap-1">{t("homeworkFeedback")}
      <textarea className={control} name="feedback" maxLength={4000} defaultValue={row.feedback ?? ""} />
    </label>
    <button className={control} disabled={review.isPending}>{t("homeworkShareReview")}</button>
    {review.isSuccess && <p role="status">{t("homeworkReviewShared")}</p>}
    {review.isError && <p role="alert">{t("requestFailed")}</p>}
  </form>;
}

function PaperHandIn({ homeworkId, request }: { homeworkId: string; request: RequestApi }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const route = `${path}${homeworkId}/paper/`;
  const roster = useQuery({
    queryKey: ["homework-paper-roster", homeworkId], queryFn: () => request<Pupil[]>(route), retry: false,
  });
  const handIn = useMutation({
    mutationFn: (data: FormData) => request(route, {
      student_id: data.get("student_id"), received_on: data.get("received_on") || undefined,
    }),
    onSuccess: () => Promise.all([
      client.invalidateQueries({ queryKey: ["homework-paper-roster", homeworkId] }),
      client.invalidateQueries({ queryKey: ["teacher-submissions", homeworkId] }),
    ]),
  });
  return <section className="grid gap-2 py-3">
    {!!roster.data?.length && <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
      event.preventDefault();
      handIn.mutate(new FormData(event.currentTarget));
    }}>
      <label className="grid gap-1">{t("homeworkPaperStudent")}
        <select className={control} name="student_id" required defaultValue="">
          <option value="">{t("homeworkPickStudent")}</option>
          {roster.data.map((pupil) => <option key={pupil.id} value={pupil.id}>
            {pupil.first_name} {pupil.last_name} · {pupil.number}
          </option>)}
        </select>
      </label>
      <label className="grid gap-1">{t("homeworkPaperDate")}
        <input className={control} name="received_on" type="date" />
      </label>
      <button className={control} disabled={handIn.isPending}>{t("homeworkMarkHandedIn")}</button>
    </form>}
    {handIn.isSuccess && <p role="status">{t("homeworkPaperRecorded")}</p>}
    {(roster.isError || handIn.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}

export function TeacherSubmissions({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [selected, setSelected] = useState("");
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
    {selected && <PaperHandIn key={selected} homeworkId={selected} request={request} />}
    {submissions.data?.length === 0 && <p>{t("emptyRecords")}</p>}
    <ul>{submissions.data?.map((row) => <li key={row.id} className="border-b border-border py-2">
      <p>{row.first_name} {row.last_name} · {row.student_number}{row.late && ` · ${t("homeworkLate")}`}</p>
      {row.paper_received_on && <p>{t("homeworkPaperHandedIn", { date: row.paper_received_on })}</p>}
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
      {row.version !== undefined && <ReviewForm row={row} homeworkId={selected} request={request} />}
    </li>)}</ul>
    {(homework.isError || submissions.isError || attachment.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
