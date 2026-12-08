import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

type Exam = { id: string; name: string; section: string; results_ready: boolean };
type Component = { id: string; subject: string; assessment: string; full_marks: number; day: string; starts_at: string };
type MarkRow = { enrollment_id: string; name: string; marks: number | null; absent: boolean; locked: boolean };
type Preview = { results: { enrollment_id: string; number: string; score: number; grade_points: number; passed: boolean; rank: number | null }[] };
const columns = ["subject", "score", "grade", "points", "remark"];

function MarkGrid({ request, component }: { request: RequestApi; component: Component }) {
  const { t } = useTranslation();
  const cache = useQueryClient();
  const refs = useRef<(HTMLInputElement | null)[]>([]);
  const [edits, setEdits] = useState<Record<string, { marks: number | null; absent: boolean }>>({});
  const key = ["exam-grid", component.id];
  const path = `school/exams/components/${component.id}/marks/`;
  const grid = useQuery({ queryKey: key, queryFn: () => request<MarkRow[]>(path), retry: false });
  const save = useMutation({
    mutationFn: () => request(path, {
      marks: Object.entries(edits).filter(([, row]) => row.marks !== null).map(
        ([enrollment_id, row]) => ({ enrollment_id, marks: row.marks, absent: row.absent }),
      ),
    }),
    onSuccess: () => { setEdits({}); void cache.invalidateQueries({ queryKey: key }); },
  });
  return (
    <form className="mt-5" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
      <div className="overflow-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left"><th scope="col">{t("personName")}</th><th scope="col">{t("marks")}</th><th scope="col">{t("attendance_absent")}</th></tr></thead>
          <tbody>{grid.data?.map((row, index) => {
            const mark = edits[row.enrollment_id] ?? row;
            return (
              <tr key={row.enrollment_id} className="border-b border-border">
                <th scope="row" className="p-2 text-left font-medium">{row.name}</th>
                <td className="p-2"><input
                  ref={(input) => { refs.current[index] = input; }}
                  aria-label={`${t("marks")} ${row.name}`} className={`${control} w-24`}
                  type="number" min="0" max={component.full_marks}
                  disabled={row.locked || mark.absent} value={mark.marks ?? ""}
                  onChange={(event) => setEdits((previous) => ({ ...previous, [row.enrollment_id]: {
                    marks: event.target.value === "" ? null : Number(event.target.value), absent: false,
                  } }))}
                  onKeyDown={(event) => {
                    const step = event.key === "ArrowUp" ? -1 : event.key === "ArrowDown" || event.key === "Enter" ? 1 : 0;
                    if (!step) return;
                    event.preventDefault();
                    for (let next = index + step; next >= 0 && next < refs.current.length; next += step) {
                      const input = refs.current[next];
                      if (input && !input.disabled) { input.focus(); break; }
                    }
                  }}
                /></td>
                <td className="p-2"><input type="checkbox" aria-label={`${t("attendance_absent")} ${row.name}`} disabled={row.locked}
                  checked={mark.absent} onChange={(event) => setEdits((previous) => ({ ...previous, [row.enrollment_id]: {
                    marks: event.target.checked ? 0 : null, absent: event.target.checked,
                  } }))} /></td>
              </tr>
            );
          })}</tbody>
        </table>
      </div>
      <button className={`${action} mt-3`} disabled={save.isPending || !Object.values(edits).some((row) => row.marks !== null)}>{t("save")}</button>
      {(grid.isError || save.isError) && <p role="alert">{t("requestFailed")}</p>}
      {save.isSuccess && <p role="status">{t("saved")}</p>}
    </form>
  );
}

function LayoutEditor({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [id, setId] = useState("");
  const save = useMutation({
    mutationFn: (values: FormData) => request<{ id: string }>(
      id ? `school/exams/templates/${id}/` : "school/exams/templates/",
      {
        name: values.get("name"), header: values.get("header"), columns: values.getAll("columns"),
        remarks: values.get("remarks"), signatures: String(values.get("signatures")).split(",")
          .map((value) => value.trim()).filter(Boolean),
      },
      id ? "PUT" : "POST",
    ),
    onSuccess: (result) => setId(result.id),
  });
  return (
    <details className="mt-5 rounded-lg border border-border p-4">
      <summary className="font-medium">{t("marksheetTemplate")}</summary>
      <form className="mt-4 grid max-w-xl gap-3" onSubmit={(event: FormEvent<HTMLFormElement>) => {
        event.preventDefault(); save.mutate(new FormData(event.currentTarget));
      }}>
        <label className="grid gap-2">{t("templateName")}<input name="name" className={control} required /></label>
        <label className="grid gap-2">{t("templateTitle")}<input name="header" className={control} required /></label>
        <fieldset className="flex flex-wrap gap-3"><legend>{t("templateColumns")}</legend>{columns.map((column) => (
          <label key={column} className="flex items-center gap-1"><input type="checkbox" name="columns" defaultChecked value={column} />{t(`column_${column}`)}</label>
        ))}</fieldset>
        <label className="grid gap-2">{t("column_remark")}<textarea name="remarks" className={control} /></label>
        <label className="grid gap-2">{t("signatures")}<input name="signatures" className={control} /></label>
        <button className={action} disabled={save.isPending}>{t("save")}</button>
        {save.isSuccess && <p role="status">{t("saved")}</p>}
        {save.isError && <p role="alert">{t("requestFailed")}</p>}
      </form>
    </details>
  );
}

export function ExamsBoard({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [examId, setExamId] = useState("");
  const [componentId, setComponentId] = useState("");
  const exams = useQuery({
    queryKey: ["exams"], queryFn: () => request<{ results: Exam[] }>("school/exams/"), retry: false,
  });
  const routine = useQuery({
    queryKey: ["exam-routine", examId], queryFn: () => request<Component[]>(`school/exams/${examId}/routine/`),
    enabled: Boolean(examId), retry: false,
  });
  const preview = useMutation({
    mutationFn: () => request<Preview>(`school/exams/${examId}/compute/`, { dry_run: true }),
  });
  const finalize = useMutation({
    mutationFn: async () => {
      await request(`school/exams/${examId}/lock/`, {}, "POST");
      await request(`school/exams/${examId}/compute/`, { dry_run: false });
    },
  });
  const component = routine.data?.find((item) => item.id === componentId);
  return (
    <section className="rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("exams")}</h2>
      <div className="mt-4 flex flex-wrap gap-3">
        <select aria-label={t("exams")} className={control} value={examId} onChange={(event) => {
          setExamId(event.target.value); setComponentId(""); preview.reset(); finalize.reset();
        }}>
          <option value="">{t("selectExam")}</option>
          {exams.data?.results.map((exam) => <option key={exam.id} value={exam.id}>{exam.name} · {exam.section}</option>)}
        </select>
        <select aria-label={t("component")} className={control} value={componentId} onChange={(event) => setComponentId(event.target.value)}>
          <option value="">{t("component")}</option>
          {routine.data?.map((item) => <option key={item.id} value={item.id}>{item.subject} · {item.assessment} · {item.day} {item.starts_at}</option>)}
        </select>
      </div>
      {component && <MarkGrid key={component.id} request={request} component={component} />}
      {examId && (
        <div className="mt-4 flex flex-wrap gap-2">
          <button className={control} disabled={preview.isPending} onClick={() => preview.mutate()}>{t("previewResults")}</button>
          <button className={action} disabled={finalize.isPending} onClick={() => finalize.mutate()}>{t("computeResults")}</button>
        </div>
      )}
      {preview.data && <ul className="my-3 divide-y divide-border">{preview.data.results.map((row) => (
        <li key={row.enrollment_id} className="flex justify-between gap-2 py-2">
          <span>{row.number}</span><span>{(row.score / 100).toFixed(2)}% · {t(row.passed ? "passed" : "failed")}{row.rank ? ` · ${row.rank}` : ""}</span>
        </li>
      ))}</ul>}
      {finalize.isSuccess && <p role="status">{t("resultsQueued")}</p>}
      {(exams.isError || routine.isError || preview.isError || finalize.isError) && <p role="alert">{t("requestFailed")}</p>}
      <LayoutEditor request={request} />
    </section>
  );
}
