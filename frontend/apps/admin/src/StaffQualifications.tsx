import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

export type Qualification = { id: string; title: string; institution: string; awarded_on: string | null };

export function StaffQualifications({ personId, items, canEdit, request }: {
  personId: string;
  items: Qualification[];
  canEdit: boolean;
  request: RequestApi;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const path = `school/records/staff/${personId}/qualifications/`;
  const reload = () => { void client.invalidateQueries({ queryKey: ["directory", "staff", personId] }); };
  const add = useMutation({
    mutationFn: (values: FormData) => request(path, {
      title: values.get("title"),
      institution: values.get("institution"),
      awarded_on: values.get("awarded_on") || null,
    }),
    onSuccess: reload,
  });
  const remove = useMutation({
    mutationFn: (id: string) => request(`${path}${id}/`, undefined, "DELETE"),
    onSuccess: reload,
  });
  return (
    <section className="grid gap-2">
      <h4 className="font-semibold">{t("staffQualifications")}</h4>
      {items.length === 0 && <p>{t("emptyRecords")}</p>}
      <ul>{items.map((item) => (
        <li key={item.id} className="flex flex-wrap items-center gap-2">
          <span>{item.title}{item.institution && ` · ${item.institution}`}</span>
          {item.awarded_on && <time dateTime={item.awarded_on}>{item.awarded_on}</time>}
          {canEdit && (
            <button type="button" className={control} disabled={remove.isPending}
              onClick={() => remove.mutate(item.id)}>{t("staffQualificationArchive")}</button>
          )}
        </li>
      ))}</ul>
      {canEdit && (
        <form className="grid gap-2" onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          add.mutate(new FormData(form), { onSuccess: () => form.reset() });
        }}>
          <label>{t("staffQualificationTitle")}<input name="title" className={control} required maxLength={150} /></label>
          <label>{t("staffQualificationInstitution")}<input name="institution" className={control} maxLength={150} /></label>
          <label>{t("staffQualificationDate")}<input name="awarded_on" type="date" className={control} /></label>
          <button type="submit" className={control} disabled={add.isPending}>{t("staffQualificationAdd")}</button>
        </form>
      )}
      {(add.isError || remove.isError) && <p role="alert">{t("requestFailed")}</p>}
    </section>
  );
}
