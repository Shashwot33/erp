import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { createColumnHelper, flexRender, getCoreRowModel, useReactTable } from "@tanstack/react-table";
import { DatePicker, NepaliDigits, type Conversion } from "@sansar/ui";
import { useState } from "react";
import { Controller, useForm } from "react-hook-form";
import { useTranslation } from "react-i18next";
import { z } from "zod";

import { ApiError } from "./api";
import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

const shape = z.object({
  first_name: z.string().trim().min(1).max(100),
  last_name: z.string().trim().min(1).max(100),
  middle_name: z.string().max(100),
  first_name_ne: z.string().max(100),
  middle_name_ne: z.string().max(100),
  last_name_ne: z.string().max(100),
  dob: z.string(),
  gender: z.enum(["female", "male", "other", "undisclosed"]),
  national_id: z.string().max(70),
  blood_group: z.string(),
});
type FormValues = z.infer<typeof shape>;
type Person = Omit<FormValues, "dob"> & { id: string; code: string; dob: string | null };
type Page = { results: Person[]; count: number; next: string | null };
const names = ["first_name", "middle_name", "last_name", "first_name_ne", "middle_name_ne", "last_name_ne"] as const;
const defaultValues: FormValues = {
  first_name: "", middle_name: "", last_name: "", first_name_ne: "", middle_name_ne: "",
  last_name_ne: "", dob: "", gender: "undisclosed", national_id: "", blood_group: "",
};
const columns = createColumnHelper<Person>();

function PersonForm({
  person,
  request,
  onClose,
}: { person?: Person; request: RequestApi; onClose: () => void }) {
  const { t } = useTranslation();
  const cache = useQueryClient();
  const [dateValid, setDateValid] = useState(true);
  const { control: formControl, register, handleSubmit, formState } = useForm<FormValues>({
    resolver: zodResolver(shape),
    defaultValues: person ? { ...person, dob: person.dob ?? "" } : defaultValues,
  });
  const datePreference = useQuery({
    queryKey: ["calendar", person?.dob ?? ""],
    queryFn: () => request<Conversion>("utils/date-convert/", {
      date: person?.dob ?? new Date().toISOString().slice(0, 10), source: "AD",
    }),
  });
  const save = useMutation({
    mutationFn: (values: FormValues) => request<Person>(
      person ? `people/${person.id}/` : "people/",
      { ...values, dob: values.dob || null },
      person ? "PATCH" : "POST",
    ),
    onSuccess: () => { void cache.invalidateQueries({ queryKey: ["people"] }); onClose(); },
  });

  return (
    <section className="rounded-lg border border-border bg-background p-6">
      <h2 className="text-xl font-semibold">{t(person ? "editPerson" : "newPerson")}</h2>
      <form className="mt-5 grid gap-4 sm:grid-cols-2" onSubmit={handleSubmit((values) => save.mutate(values))}>
        {names.map((field) => (
          <label className="grid gap-2 text-sm" key={field}>
            {t(field)}
            <input
              className={control}
              maxLength={100}
              {...register(field)}
              required={field === "first_name" || field === "last_name"}
            />
            {formState.errors[field] && <span className="text-red-700">{t("invalidField")}</span>}
          </label>
        ))}
        <Controller
          name="dob"
          control={formControl}
          render={({ field }) => (
            <DatePicker
              key={datePreference.data?.preferred_calendar ?? "loading"}
              label={t("dob")}
              calendarLabel={t("calendar")}
              invalidDate={t("invalidDate")}
              value={field.value}
              initialCalendar={datePreference.data?.preferred_calendar ?? "AD"}
              initialBs={person?.dob ? datePreference.data?.bs : undefined}
              onChange={field.onChange}
              onValidityChange={setDateValid}
              convert={(date, source) => request<Conversion>("utils/date-convert/", { date, source })}
            />
          )}
        />
        <label className="grid gap-2 text-sm">
          {t("gender")}
          <select className={control} {...register("gender")}>
            {(["female", "male", "other", "undisclosed"] as const).map((gender) => (
              <option key={gender} value={gender}>{t(gender)}</option>
            ))}
          </select>
        </label>
        <label className="grid gap-2 text-sm">
          {t("national_id")}
          <input className={control} {...register("national_id")} maxLength={70} />
        </label>
        <label className="grid gap-2 text-sm">
          {t("blood_group")}
          <select className={control} {...register("blood_group")}>
            <option value="">{t("unspecified")}</option>
            {["A+", "A-", "B+", "B-", "AB+", "AB-", "O+", "O-"].map((value) => (
              <option key={value} value={value}>{value}</option>
            ))}
          </select>
        </label>
        {save.isError && <p role="alert" className="text-red-700 sm:col-span-2">{t("saveError")}</p>}
        <div className="flex gap-2 sm:col-span-2">
          <button className={action} disabled={!dateValid || save.isPending}>{t("save")}</button>
          <button className={control} type="button" onClick={onClose}>{t("cancel")}</button>
        </div>
      </form>
    </section>
  );
}

export function People({ request }: { request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const [query, setQuery] = useState("");
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Person | "new" | null>(null);
  const list = useQuery({
    queryKey: ["people", query, page],
    queryFn: () => request<Page>(`people/?${new URLSearchParams({ q: query, page: String(page) })}`),
    retry: false,
  });
  const table = useReactTable({
    data: list.data?.results ?? [],
    columns: [
      columns.accessor("code", {
        header: t("personCode"),
        cell: ({ getValue }) => i18n.language === "ne" ? <NepaliDigits value={getValue()} /> : getValue(),
      }),
      columns.display({
        id: "name",
        header: t("personName"),
        cell: ({ row }) => {
          const person = row.original;
          return (
            <button type="button" className="text-left font-medium text-primary underline" onClick={() => setEditing(person)}>
              {person.first_name} {person.last_name}
            </button>
          );
        },
      }),
      columns.accessor("gender", { header: t("gender"), cell: ({ getValue }) => t(getValue()) }),
    ],
    getCoreRowModel: getCoreRowModel(),
    getRowId: (row) => row.id,
  });

  if (editing) return <PersonForm key={editing === "new" ? "new" : editing.id} request={request} person={editing === "new" ? undefined : editing} onClose={() => setEditing(null)} />;

  const forbidden = list.error instanceof ApiError && list.error.status === 403;
  return (
    <section className="rounded-lg border border-border bg-background p-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">{t("people")}</h1>
        {!forbidden && <button className={action} type="button" onClick={() => setEditing("new")}>{t("newPerson")}</button>}
      </div>
      {!forbidden && (
        <label className="mt-5 grid max-w-sm gap-2 text-sm">
          {t("searchPeople")}
          <input className={control} value={query} onChange={(event) => { setQuery(event.target.value); setPage(1); }} />
        </label>
      )}
      {list.isPending && <p className="mt-5" role="status">{t("loading")}</p>}
      {list.isError && <p className="mt-5 text-red-700" role="alert">{t(forbidden ? "forbidden" : "loadError")}</p>}
      {list.isSuccess && (
        table.getRowModel().rows.length ? (
          <div className="mt-5 overflow-auto">
            <table className="w-full text-sm">
              <thead>
                {table.getHeaderGroups().map((group) => <tr key={group.id}>{group.headers.map((header) => (
                  <th key={header.id} scope="col" className="border-b border-border p-3 text-left">{flexRender(header.column.columnDef.header, header.getContext())}</th>
                ))}</tr>)}
              </thead>
              <tbody>
                {table.getRowModel().rows.map((row) => <tr key={row.id}>{row.getVisibleCells().map((cell) => (
                  <td key={cell.id} className="border-b border-border p-3">{flexRender(cell.column.columnDef.cell, cell.getContext())}</td>
                ))}</tr>)}
              </tbody>
            </table>
          </div>
        ) : <p className="mt-5 text-sm">{t("emptyPeople")}</p>
      )}
      {list.isSuccess && (page > 1 || list.data.next) && (
        <nav className="mt-4 flex gap-2" aria-label={t("pagination")}>
          <button className={control} disabled={page === 1} onClick={() => setPage((value) => value - 1)}>{t("previous")}</button>
          <button className={control} disabled={!list.data.next} onClick={() => setPage((value) => value + 1)}>{t("next")}</button>
        </nav>
      )}
    </section>
  );
}
