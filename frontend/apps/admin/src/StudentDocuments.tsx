import { useMutation, useQuery } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

type DocumentRow = { id: string; file_id: string; title: string; kind: string; expires_on: string | null };

export function StudentDocuments({ student, request }: { student: string; request: RequestApi }) {
  const { t } = useTranslation();
  const path = `school/students/${student}/documents/`;
  const documents = useQuery({
    queryKey: ["student-documents", student], queryFn: () => request<DocumentRow[]>(path), retry: false,
  });
  const upload = useMutation({
    mutationFn: async (values: FormData) => {
      const file = values.get("file");
      if (!(file instanceof File) || file.size === 0) throw new Error("Missing document");
      const data = new FormData();
      data.append("file", file);
      const fileId = (await request<{ id: string }>("files/", data)).id;
      return request<DocumentRow>(path, {
        file_id: fileId, title: values.get("title"), kind: values.get("kind"),
        expires_on: values.get("expires_on") || null,
      });
    },
    onSuccess: () => { void documents.refetch(); },
  });
  const retrieve = useMutation({
    mutationFn: (id: string) => request<{ url: string }>(`files/${id}/download/`),
  });
  return (
    <div className="grid gap-3">
      {documents.isPending && <p role="status">{t("loading")}</p>}
      {documents.data?.length === 0 && <p>{t("emptyRecords")}</p>}
      <ul>{documents.data?.map((row) => (
        <li key={row.id} className="flex flex-wrap items-center gap-2 border-b border-border py-2">
          <span>{row.title}{row.kind && ` · ${t(`documentKind_${row.kind}`, { defaultValue: row.kind })}`}</span>
          {row.expires_on && <time dateTime={row.expires_on}>{row.expires_on}</time>}
          <button type="button" className={control} onClick={() => retrieve.mutate(row.file_id)}>{t("documentOpenLink")}</button>
          {retrieve.variables === row.file_id && retrieve.data && <a className="text-primary underline" href={retrieve.data.url}>{t("documentDownload")}</a>}
        </li>
      ))}</ul>
      <form className="grid gap-2" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        upload.mutate(new FormData(form), { onSuccess: () => form.reset() });
      }}>
        <label>{t("documentTitle")}<input name="title" className={control} required maxLength={150} /></label>
        <label>{t("documentKind")}
          <select name="kind" className={control}><option value="">{t("unspecified")}</option>
            {["admission", "certificate", "consent", "other"].map((kind) => <option key={kind} value={kind}>{t(`documentKind_${kind}`)}</option>)}
          </select>
        </label>
        <label>{t("documentExpiry")}<input type="date" name="expires_on" className={control} /></label>
        <label>{t("documentPdf")}<input type="file" name="file" accept="application/pdf" className={control} required /></label>
        <button className={control} disabled={upload.isPending}>{t("save")}</button>
      </form>
      {(documents.isError || upload.isError || retrieve.isError) && <p role="alert">{t("requestFailed")}</p>}
    </div>
  );
}
