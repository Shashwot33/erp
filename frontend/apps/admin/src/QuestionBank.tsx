import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

type Item = { id: string; subject: string; chapter: string; prompt: string; marks: number; approved: boolean };
type Bank = { enabled: boolean; can_review: boolean; questions: Item[] };

export function QuestionBank({ request, download }: {
  request: RequestApi;
  download?: (path: string, data: unknown) => Promise<Blob>;
}) {
  const { t, i18n } = useTranslation();
  const client = useQueryClient();
  const [selected, setSelected] = useState<string[]>([]);
  const key = ["question-bank"];
  const path = "school/questions/";
  const bank = useQuery({ queryKey: key, queryFn: () => request<Bank>(path), retry: false });
  const refresh = () => client.invalidateQueries({ queryKey: key });
  const draft = useMutation({
    mutationFn: (form: FormData) => request(path, {
      subject: form.get("subject"), chapter: form.get("chapter"), marks: Number(form.get("marks")),
      language: i18n.resolvedLanguage === "ne" ? "ne" : "en",
    }),
    onSuccess: refresh,
  });
  const approve = useMutation({
    mutationFn: (id: string) => request(`${path}${id}/approve/`, {}), onSuccess: refresh,
  });
  const paper = useMutation({
    mutationFn: async (form: FormData) => {
      if (!download) return;
      const file = await download(`${path}paper/`, {
        question_ids: selected, title: form.get("title"), expected_marks: Number(form.get("marks")),
      });
      const url = URL.createObjectURL(file);
      const link = document.createElement("a");
      link.href = url;
      link.download = "question-paper.pdf";
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  });
  return <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
    <h2 className="text-xl font-semibold">{t("questionBank")}</h2>
    {bank.isPending && <p role="status">{t("loading")}</p>}
    {bank.data && !bank.data.enabled && <p>{t("questionBankDisabled")}</p>}
    {bank.data?.enabled && <>
      <form className="grid gap-2" onSubmit={(event) => { event.preventDefault(); draft.mutate(new FormData(event.currentTarget)); }}>
        <label>{t("subject")}<input name="subject" className={control} maxLength={100} required /></label>
        <label>{t("questionChapter")}<input name="chapter" className={control} maxLength={120} required /></label>
        <label>{t("questionMarks")}<input name="marks" className={control} type="number" min={1} max={100} required /></label>
        <button className={control} disabled={draft.isPending}>{t("questionGenerate")}</button>
      </form>
      <ul className="divide-y divide-border">{bank.data.questions.map((item) => <li key={item.id} className="grid gap-1 py-2">
        <span>{item.subject} · {item.chapter} · {item.marks}</span>
        <strong>{item.prompt}</strong>
        <span>{t(item.approved ? "questionApproved" : "questionDraft")}</span>
        {item.approved && download && <label><input type="checkbox" checked={selected.includes(item.id)}
          onChange={(event) => {
            const add = event.currentTarget.checked;
            setSelected((previous) => add ? [...previous, item.id] : previous.filter((id) => id !== item.id));
          }} /> {t("questionInclude")}</label>}
        {!item.approved && bank.data?.can_review && <button type="button" className={control}
          disabled={approve.isPending} onClick={() => approve.mutate(item.id)}>{t("questionApprove")}</button>}
      </li>)}</ul>
      {selected.length > 0 && download && <form className="grid gap-2" onSubmit={(event) => { event.preventDefault(); paper.mutate(new FormData(event.currentTarget)); }}>
        <label>{t("questionPaperTitle")}<input name="title" className={control} maxLength={150} required /></label>
        <label>{t("questionPaperMarks")}<input name="marks" className={control} type="number" min={1} max={4000} required /></label>
        <button className={control} disabled={paper.isPending}>{t("questionDownload")}</button>
      </form>}
    </>}
    {(bank.isError || draft.isError || approve.isError || paper.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
