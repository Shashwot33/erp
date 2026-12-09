import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { TeacherSubmissions } from "./TeacherSubmissions";
import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

type Assignment = {
  academic_year_id: string;
  section_id: string;
  subject_id: string;
  section_name: string;
  subject_name: string;
  slots: { weekday: number; starts_at: string; ends_at: string }[];
};

export function TeacherTools({ request }: { request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const [mode, setMode] = useState<"notice" | "homework">("notice");
  const [selected, setSelected] = useState("");
  const [thread, setThread] = useState("");
  const query = useQueryClient();
  const discussions = useQuery({
    queryKey: ["teacher-threads"],
    queryFn: () => request<{ id: string; subject: string }[]>("school/portal/threads/"),
    retry: false,
  });
  const messagePath = `school/portal/threads/${thread}/messages/`;
  const conversation = useQuery({
    queryKey: ["teacher-messages", thread],
    queryFn: () => request<{ id: string; body: string }[]>(messagePath),
    enabled: Boolean(thread), retry: false,
  });
  const reply = useMutation({
    mutationFn: (body: string) => request(messagePath, { body }),
    onSuccess: () => { void query.invalidateQueries({ queryKey: ["teacher-messages", thread] }); },
  });
  const timetable = useQuery({
    queryKey: ["teacher-timetable"],
    queryFn: () => request<Assignment[]>("school/portal/teacher/timetable/"),
    retry: false,
  });
  const key = (item: Assignment) => `${item.section_id}:${item.subject_id}`;
  const assignment = timetable.data?.find((item) => key(item) === selected);
  const submit = useMutation({
    mutationFn: async (form: FormData) => {
      if (!assignment) throw new Error("Missing assignment");
      const details = {
        year_id: assignment.academic_year_id,
        section_id: assignment.section_id,
        title: String(form.get("title")),
      };
      if (mode === "notice") {
        return request("school/portal/teacher/notices/", {
          ...details, body: String(form.get("message")), published_on: String(form.get("day")),
        });
      }
      const file = form.get("attachment");
      let fileId = null;
      if (file instanceof File && file.size > 0) {
        const asset = new FormData();
        asset.append("file", file);
        fileId = (await request<{ id: string }>("files/", asset)).id;
      }
      return request("school/portal/teacher/homework/", {
        ...details, subject_id: assignment.subject_id, instructions: String(form.get("message")),
        due_on: String(form.get("day")), file_id: fileId, allow_late: form.has("allow_late"),
      });
    },
    onSuccess: () => query.invalidateQueries({ queryKey: ["teacher-homework"] }),
  });
  const weekday = new Intl.DateTimeFormat(i18n.language, { weekday: "long", timeZone: "UTC" });
  return (
    <section className="rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("teacherTools")}</h2>
      <h3 className="mt-4 font-semibold">{t("timetable")}</h3>
      <ul className="my-3 divide-y divide-border">
        {timetable.data?.map((item) => (
          <li key={key(item)} className="py-2">
            {item.section_name} · {item.subject_name}
            <ul>{item.slots.map((slot) => (
              <li key={`${slot.weekday}:${slot.starts_at}`} className="text-sm">
                {weekday.format(new Date(Date.UTC(2024, 0, 1 + slot.weekday)))} · {slot.starts_at.slice(0, 5)}–{slot.ends_at.slice(0, 5)}
              </li>
            ))}</ul>
          </li>
        ))}
      </ul>
      {!!timetable.data?.length && (
        <form className="grid max-w-xl gap-3" onSubmit={(event: FormEvent<HTMLFormElement>) => {
          event.preventDefault(); const form = event.currentTarget;
          submit.mutate(new FormData(form), { onSuccess: () => form.reset() });
        }}>
          <label className="grid gap-2">{t("section")}
            <select className={control} value={selected} onChange={(event) => setSelected(event.target.value)} required>
              <option value="">{t("section")}</option>
              {timetable.data.map((item) => <option key={key(item)} value={key(item)}>{item.section_name} · {item.subject_name}</option>)}
            </select>
          </label>
          <label className="grid gap-2">{t("messageType")}
            <select className={control} value={mode} onChange={(event) => setMode(event.target.value === "notice" ? "notice" : "homework")}>
              <option value="notice">{t("postNotice")}</option><option value="homework">{t("postHomework")}</option>
            </select>
          </label>
          <label className="grid gap-2">{t("templateTitle")}<input className={control} name="title" required maxLength={150} /></label>
          <label className="grid gap-2">{t("teacherMessage")}<textarea className={control} name="message" required maxLength={10000} /></label>
          <label className="grid gap-2">{t("day")}<input className={control} type="date" name="day" required /></label>
          {mode === "homework" && <label className="grid gap-2">{t("attachment")}<input className={control} name="attachment" type="file" accept=".pdf,.png,.jpeg,.jpg" /></label>}
          {mode === "homework" && <label><input type="checkbox" name="allow_late" /> {t("allowLateHomework")}</label>}
          <button className={action} disabled={submit.isPending}>{t(mode === "notice" ? "postNotice" : "postHomework")}</button>
        </form>
      )}
      {submit.isSuccess && <p role="status">{t("saved")}</p>}
      {(submit.isError || timetable.isError) && <p role="alert">{t("requestFailed")}</p>}
      <TeacherSubmissions request={request} />
      {Boolean(discussions.data?.length) && (
        <div className="mt-6 border-t border-border pt-4">
          <label className="grid gap-2">{t("familyMessages")}
            <select className={control} value={thread} onChange={(event) => setThread(event.target.value)}>
              <option value="">{t("familyMessages")}</option>
              {discussions.data?.map((item) => <option key={item.id} value={item.id}>{item.subject}</option>)}
            </select>
          </label>
          {conversation.data?.map((item) => <p className="my-2 rounded-md bg-muted p-2" key={item.id}>{item.body}</p>)}
          {thread && <form className="mt-4 grid gap-2" onSubmit={(event: FormEvent<HTMLFormElement>) => {
            event.preventDefault(); const form = event.currentTarget;
            reply.mutate(String(new FormData(form).get("body")), { onSuccess: () => form.reset() });
          }}>
            <label className="grid gap-2">{t("teacherMessage")}<textarea className={control} name="body" required maxLength={5000} /></label>
            <button className={action} disabled={reply.isPending}>{t("reply")}</button>
          </form>}
          {(conversation.isError || reply.isError) && <p role="alert">{t("requestFailed")}</p>}
        </div>
      )}
    </section>
  );
}
