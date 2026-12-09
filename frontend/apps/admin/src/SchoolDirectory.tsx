import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { StaffSummary, type StaffAttendance, type StaffPayroll } from "./StaffSummary";
import { StaffTeaching, type TeachingAssignment } from "./StaffTeaching";
import { StaffQualifications, type Qualification } from "./StaffQualifications";
import { control } from "./controls";
import type { RequestApi } from "./useSession";

const kinds = ["student", "guardian", "staff"] as const;
type Kind = typeof kinds[number];
type Person = { id: string; code: string; first_name: string; last_name: string };
type DirectoryLink = { id: string; primary_code: string; source_code: string };
type RecordDetail = Person & {
  can_group?: boolean;
  qualifications?: Qualification[];
  staff_account_linked?: boolean;
  can_link_staff_account?: boolean;
  staff_attendance?: StaffAttendance[];
  staff_payroll?: StaffPayroll;
  teaching_assignments?: TeachingAssignment[];
  links?: DirectoryLink[];
  contacts: { phone: string; email: string }[];
  children?: (Omit<Person, "code"> & { number: string })[];
  contract?: { title: string; starts_on: string; ends_on: string | null };
};

export function SchoolDirectory({ request, download }: {
  request: RequestApi;
  download?: (path: string, data: unknown, method?: string) => Promise<Blob>;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [secondary, setSecondary] = useState("");
  const [kind, setKind] = useState<Kind>("student");
  const [search, setSearch] = useState("");
  const [page, setPage] = useState(1);
  const [expiryPage, setExpiryPage] = useState(1);
  const [watch, setWatch] = useState(false);
  const [review, setReview] = useState(false);
  const [person, setPerson] = useState<Person | null>(null);
  const base = `school/records/${kind}/`;
  const filters = new URLSearchParams({ q: search, page: String(page) });
  const results = useQuery({
    queryKey: ["directory", kind, search, page],
    queryFn: () => request<{ results: Person[]; next: string | null; previous: string | null }>(`${base}?${filters}`),
    retry: false,
  });
  const expiry = useQuery({
    queryKey: ["directory-documents-expiring", expiryPage],
    queryFn: () => request<{ results: { id: string; title: string; first_name: string; last_name: string; expires_on: string }[]; next: string | null; previous: string | null }>(`school/records/document-expiry/?page=${expiryPage}`),
    enabled: watch, retry: false,
  });
  const duplicateSignals = useQuery({
    queryKey: ["directory-duplicate-signals"],
    queryFn: () => request<{ channel: "phone" | "email"; value: string; matches: number }[]>("school/records/duplicate-signals/"),
    enabled: review, retry: false,
  });
  const detail = useQuery({
    queryKey: ["directory", kind, person?.id],
    queryFn: () => request<RecordDetail>(`${base}${person?.id}/`),
    enabled: Boolean(person),
    retry: false,
  });
  const changeGrouping = useMutation({
    mutationFn: (change: { source: string; primary: string } | { link: string }) =>
      "link" in change ? request(`${base}links/${change.link}/`, undefined, "DELETE")
        : request(`${base}links/`, { source_id: change.source, primary_id: change.primary }),
    onSuccess: () => { setSecondary(""); void client.invalidateQueries({ queryKey: ["directory"] }); },
  });
  const exportRecords = useMutation({
    mutationFn: () => {
      if (!download) throw new Error("Download is unavailable");
      return download(`${base}export/?${new URLSearchParams({ q: search })}`, undefined, "GET");
    },
    onSuccess: (content) => {
      const url = URL.createObjectURL(content);
      const link = document.createElement("a");
      link.href = url;
      link.download = `school-${kind}-directory.csv`;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    },
  });
  return (
    <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("schoolDirectory")}</h2>
      <div className="flex flex-wrap gap-2">
        {kinds.map((item) => (
          <button key={item} type="button" className={control} aria-pressed={kind === item}
            onClick={() => { setKind(item); setPage(1); setPerson(null); }}>
            {t(`directory_${item}`)}
          </button>
        ))}
      </div>
      <label className="grid gap-1">{t("directorySearch")}
        <input className={control} value={search} maxLength={100}
          onChange={(event) => { setSearch(event.currentTarget.value); setPage(1); setPerson(null); }} />
      </label>
      {download && <button type="button" className={control}
        disabled={!results.isSuccess || exportRecords.isPending} onClick={() => exportRecords.mutate()}>{t("directoryExport")}</button>}
      {(results.isError || detail.isError || exportRecords.isError) && <p role="alert">{t("requestFailed")}</p>}
      {results.isPending && <p role="status">{t("loading")}</p>}
      {results.data?.results.length === 0 && <p>{t("emptyRecords")}</p>}
      <ul>{results.data?.results.map((row) => (
        <li key={row.id} className="flex flex-wrap justify-between gap-2 border-b border-border py-2">
          <button type="button" className="text-primary underline" onClick={() => { setPerson(row); setSecondary(""); changeGrouping.reset(); }}>{row.first_name} {row.last_name}</button>
          <span>{row.code}</span>
        </li>
      ))}</ul>
      <div className="flex gap-2">
        {results.data?.previous && <button type="button" className={control} onClick={() => { setPage(page - 1); setPerson(null); }}>{t("back")}</button>}
        {results.data?.next && <button type="button" className={control} onClick={() => { setPage(page + 1); setPerson(null); }}>{t("next")}</button>}
      </div>
      <button type="button" className={control} aria-expanded={watch} onClick={() => setWatch(!watch)}>{t("directoryDocumentWatch")}</button>
      {watch && <section>
        {expiry.isPending && <p role="status">{t("loading")}</p>}
        {expiry.isError && <p role="alert">{t("requestFailed")}</p>}
        {expiry.data?.results.length === 0 && <p>{t("emptyRecords")}</p>}
        <ul>{expiry.data?.results.map((row) => <li key={row.id}>{row.first_name} {row.last_name} · {row.title} · <time dateTime={row.expires_on}>{row.expires_on}</time></li>)}</ul>
        {expiry.data?.previous && <button type="button" className={control} onClick={() => setExpiryPage(expiryPage - 1)}>{t("back")}</button>}
        {expiry.data?.next && <button type="button" className={control} onClick={() => setExpiryPage(expiryPage + 1)}>{t("next")}</button>}
      </section>}
      <button type="button" className={control} aria-expanded={review} onClick={() => setReview(!review)}>{t("directoryDuplicates")}</button>
      {review && <section>
        {duplicateSignals.isPending && <p role="status">{t("loading")}</p>}
        {duplicateSignals.isError && <p role="alert">{t("requestFailed")}</p>}
        {duplicateSignals.data?.length === 0 && <p>{t("emptyRecords")}</p>}
        {!!duplicateSignals.data?.length && <p>{t("directoryDuplicateHint")}</p>}
        <ul>{duplicateSignals.data?.map((row) => (
          <li key={`${row.channel}:${row.value}`} className="flex items-center gap-2">
            <span>{t("directoryDuplicateCount", { count: row.matches })}</span>
            <button type="button" className={control} onClick={() => { setSearch(row.value); setPage(1); setPerson(null); }}>{row.value}</button>
          </li>
        ))}</ul>
      </section>}
      {detail.data && (
        <article className="grid gap-2 rounded border border-border p-3">
          <h3 className="font-semibold">{detail.data.first_name} {detail.data.last_name}</h3>
          {detail.data.contacts.map((item, index) => <p key={index}>{[item.phone, item.email].filter(Boolean).join(" · ")}</p>)}
          {!!detail.data.children?.length && <section><h4>{t("directoryChildren")}</h4>
            <ul>{detail.data.children.map((child) => <li key={child.id}>{child.first_name} {child.last_name} · {child.number}</li>)}</ul>
          </section>}
          {!!detail.data.links?.length && <ul>{detail.data.links.map((link) => (
            <li className="flex flex-wrap items-center gap-2" key={link.id}>
              <span>{t("directoryGroupPair", { primary: link.primary_code, secondary: link.source_code })}</span>
              {detail.data?.can_group && <button type="button" className={control} disabled={changeGrouping.isPending}
                onClick={() => changeGrouping.mutate({ link: link.id })}>{t("directoryUndoGroup")}</button>}
            </li>
          ))}</ul>}
          {detail.data.can_group && search.trim() && (results.data?.results.length ?? 0) > 1 && (
            <form className="grid gap-2" onSubmit={(event) => {
              event.preventDefault();
              const primary = detail.data?.id;
              if (primary && secondary) changeGrouping.mutate({ primary, source: secondary });
            }}>
              <p>{t("directoryGroupingHelp")}</p>
              <label>{t("directorySecondary")}
                <select className={control} value={secondary} required onChange={(event) => setSecondary(event.currentTarget.value)}>
                  <option value="">{t("unspecified")}</option>
                  {results.data?.results.filter((row) => row.id !== person?.id).map((row) => (
                    <option key={row.id} value={row.id}>{row.first_name} {row.last_name} · {row.code}</option>
                  ))}
                </select>
              </label>
              <button type="submit" className={control} disabled={!secondary || changeGrouping.isPending}>{t("directoryGroupConfirm")}</button>
            </form>
          )}
          {changeGrouping.isError && <p role="alert">{t("requestFailed")}</p>}
          {kind === "staff" && <StaffSummary attendance={detail.data.staff_attendance} payroll={detail.data.staff_payroll} />}
          {kind === "staff" && <StaffTeaching key={`teaching-${detail.data.id}`} personId={detail.data.id}
            assignments={detail.data.teaching_assignments ?? []} linked={detail.data.staff_account_linked ?? false}
            canEdit={detail.data.can_link_staff_account ?? false} request={request} />}
          {kind === "staff" && <StaffQualifications key={detail.data.id} personId={detail.data.id}
            items={detail.data.qualifications ?? []} canEdit={detail.data.can_group ?? false} request={request} />}
          {detail.data.contract && <p>{detail.data.contract.title} · <time>{detail.data.contract.starts_on}</time>
            {detail.data.contract.ends_on && <> · <time>{detail.data.contract.ends_on}</time></>}
          </p>}
        </article>
      )}
    </section>
  );
}
