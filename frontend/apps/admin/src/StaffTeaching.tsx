import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

export type TeachingAssignment = { id: string; year: string; classroom: string; section: string; subject: string };

export function StaffTeaching({ personId, linked, assignments, canEdit, request }: {
  personId: string;
  linked: boolean;
  assignments: TeachingAssignment[];
  canEdit: boolean;
  request: RequestApi;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const save = useMutation({
    mutationFn: (identifier: string) => request(`school/records/staff/${personId}/account/`, { identifier }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["directory", "staff", personId] }),
  });
  return (
    <section className="grid gap-2">
      <h4 className="font-semibold">{t("staffTeachingAssignments")}</h4>
      {assignments.length === 0 && <p>{t(linked ? "emptyRecords" : "staffAccountUnlinked")}</p>}
      <ul>{assignments.map((item) => (
        <li key={item.id}>{item.subject} · {item.classroom} · {item.section} · {item.year}</li>
      ))}</ul>
      {canEdit && (
        <form className="grid gap-2" onSubmit={(event) => {
          event.preventDefault();
          const form = event.currentTarget;
          const identifier = String(new FormData(form).get("identifier")).trim();
          if (identifier) save.mutate(identifier, { onSuccess: () => form.reset() });
        }}>
          <label>{t("staffAccountIdentifier")}<input name="identifier" className={control} required maxLength={254} /></label>
          <button type="submit" className={control} disabled={save.isPending}>{t("staffAccountLink")}</button>
          {linked && <button type="button" className={control} disabled={save.isPending}
            onClick={() => save.mutate("")}>{t("staffAccountUnlink")}</button>}
        </form>
      )}
      {save.isError && <p role="alert">{t("requestFailed")}</p>}
    </section>
  );
}
