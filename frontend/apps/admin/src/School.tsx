import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { lazy, Suspense, useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import { ExamsBoard } from "./Exams";
import { FinanceDesk } from "./FinanceDesk";
import { AttendanceBoard, CollectionCounter, MonthlyBillingAdmin } from "./SchoolOperations";
import type { RequestApi } from "./useSession";
import { TeacherTools } from "./TeacherTools";

const WorkspacePreview = lazy(() => import("./WorkspacePreview").then((module) => ({ default: module.WorkspacePreview })));
const QuestionBank = lazy(() => import("./QuestionBank").then((module) => ({ default: module.QuestionBank })));
const GateDesk = lazy(() => import("./GateDesk").then((module) => ({ default: module.GateDesk })));
const CameraRegistry = lazy(() => import("./CameraRegistry").then((module) => ({ default: module.CameraRegistry })));
const StudentRecordPanel = lazy(() => import("./StudentRecordPanel").then((module) => ({ default: module.StudentRecordPanel })));
const SchoolDirectory = lazy(() => import("./SchoolDirectory").then((module) => ({ default: module.SchoolDirectory })));
const StudentDocuments = lazy(() => import("./StudentDocuments").then((module) => ({ default: module.StudentDocuments })));
const SchoolIdentity = lazy(() => import("./SchoolIdentity").then((module) => ({ default: module.SchoolIdentity })));

type Page<T> = { count: number; results: T[] };
type Named = { id: string; name: string };
type Section = Named & { class_name: string };
type Student = {
  school_email?: string | null;
  id: string; number: string; first_name: string; last_name: string; dob: string | null; status: string;
};
type Stage = "new" | "applied" | "accepted" | "declined" | "admitted";
type Inquiry = { id: string; first_name: string; last_name: string; contact: string; stage: Stage; application_id: string | null };
const stages: Stage[] = ["new", "applied", "accepted", "declined", "admitted"];

function formValues(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget));
}

function YearSetup({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [step, setStep] = useState<"year" | "class">("year");
  const cache = useQueryClient();
  const save = useMutation({
    mutationFn: ({ path, values }: { path: string; values: object }) => request(path, values),
    onSuccess: (_, input) => {
      void cache.invalidateQueries({ queryKey: ["school", input.path] });
      if (input.path === "academic-years/") setStep("class");
    },
  });

  return (
    <section className="max-w-xl rounded-lg border border-border bg-background p-6">
      <h2 className="text-xl font-semibold">{t("academicSetup")}</h2>
      <div className="mt-4 flex gap-2">
        <button className={control} aria-pressed={step === "year"} onClick={() => setStep("year")}>{t("academicYear")}</button>
        <button className={control} aria-pressed={step === "class"} onClick={() => setStep("class")}>{t("classSetup")}</button>
      </div>
      {step === "year" ? (
        <form className="mt-5 grid gap-4" onSubmit={(event) => save.mutate({ path: "academic-years/", values: { ...formValues(event), active: true } })}>
          <label className="grid gap-2">{t("academicYear")}<input name="name" className={control} required /></label>
          <label className="grid gap-2">{t("startsOn")}<input name="starts_on" type="date" className={control} required /></label>
          <label className="grid gap-2">{t("endsOn")}<input name="ends_on" type="date" className={control} required /></label>
          <label className="grid gap-2">{t("calendar")}<select name="calendar" className={control}><option>BS</option><option>AD</option></select></label>
          <button className={action} disabled={save.isPending}>{t("save")}</button>
        </form>
      ) : (
        <form className="mt-5 grid gap-4" onSubmit={(event) => {
          const data = formValues(event);
          save.mutate({ path: "sections/", values: {
            name: data.name, program: data.program, order: Number(data.order),
            sections: String(data.sections).split(",").map((value) => value.trim()).filter(Boolean),
          } });
        }}>
          <label className="grid gap-2">{t("program")}<input name="program" className={control} required /></label>
          <label className="grid gap-2">{t("className")}<input name="name" className={control} required /></label>
          <label className="grid gap-2">{t("classOrder")}<input name="order" className={control} type="number" min="1" required /></label>
          <label className="grid gap-2">{t("sectionsCsv")}<input name="sections" className={control} required /></label>
          <button className={action} disabled={save.isPending}>{t("save")}</button>
        </form>
      )}
      {save.isError && <p role="alert" className="mt-3 text-red-700">{t("requestFailed")}</p>}
      {save.isSuccess && <p role="status" className="mt-3">{t("saved")}</p>}
    </section>
  );
}

function AdmissionPipeline({ request, rootRequest }: { request: RequestApi; rootRequest: RequestApi }) {
  const { t } = useTranslation();
  const cache = useQueryClient();
  const [selected, setSelected] = useState<Inquiry | null>(null);
  const inquiries = useQuery({ queryKey: ["school", "inquiries/"], queryFn: () => request<Page<Inquiry>>("inquiries/"), retry: false });
  const years = useQuery({ queryKey: ["school", "academic-years/"], queryFn: () => request<Page<Named>>("academic-years/"), retry: false });
  const sections = useQuery({ queryKey: ["school", "sections/"], queryFn: () => request<Page<Section>>("sections/"), retry: false });
  const forms = useQuery({ queryKey: ["school", "application-forms/"], queryFn: () => request<Page<Named>>("application-forms/"), retry: false });
  const districts = useQuery({
    queryKey: ["people", "districts"],
    queryFn: () => rootRequest<{ id: number; name: string }[]>("people/districts/"),
    enabled: selected?.stage === "accepted",
    retry: false,
  });
  const save = useMutation({
    mutationFn: ({ path, values }: { path: string; values?: object }) => request(path, values, "POST"),
    onSuccess: () => { setSelected(null); void cache.invalidateQueries({ queryKey: ["school"] }); },
  });

  return (
    <section>
      <h2 className="text-xl font-semibold">{t("admissions")}</h2>
      <form className="my-4 flex flex-wrap gap-2" onSubmit={(event) => {
        const data = formValues(event);
        save.mutate({ path: "inquiries/", values: data });
      }}>
        <input aria-label={t("first_name")} placeholder={t("first_name")} name="first_name" className={control} required />
        <input aria-label={t("last_name")} placeholder={t("last_name")} name="last_name" className={control} required />
        <input aria-label={t("contact")} placeholder={t("contact")} name="contact" className={control} required />
        <button className={action} disabled={save.isPending}>{t("addInquiry")}</button>
      </form>
      <div className="my-5 grid gap-3 lg:grid-cols-5">
        {stages.map((stage) => (
          <section key={stage} className="min-w-0 rounded-lg border border-border bg-background p-3">
            <h3 className="text-sm font-semibold">{t(`stage_${stage}`)}</h3>
            {inquiries.data?.results.filter((item) => item.stage === stage).map((item) => (
              <button key={item.id} type="button" className="mt-2 block w-full rounded-md bg-muted p-2 text-left text-sm" onClick={() => setSelected(item)}>
                {item.first_name} {item.last_name}
              </button>
            ))}
          </section>
        ))}
      </div>
      {selected && (
        <article className="rounded-lg border border-border bg-background p-5">
          <h3 className="font-semibold">{selected.first_name} {selected.last_name}</h3>
          {selected.stage === "new" && (
            <>
              {!forms.data?.results.length && <button className={control} onClick={() => save.mutate({
                path: "application-forms/", values: { name: t("basicApplication"), schema: { type: "object" } },
              })}>{t("createApplicationForm")}</button>}
              <form className="mt-3 flex flex-wrap gap-2" onSubmit={(event) => {
                const values = formValues(event);
                save.mutate({ path: "applications/", values: { ...values, inquiry_id: selected.id, fields: {} } });
              }}>
                <select name="form_id" className={control} aria-label={t("applicationForm")} required>
                  <option value="">{t("applicationForm")}</option>
                  {forms.data?.results.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
                <select name="year_id" className={control} aria-label={t("academicYear")} required>
                  <option value="">{t("academicYear")}</option>
                  {years.data?.results.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}
                </select>
                <select name="section_id" className={control} aria-label={t("section")} required>
                  <option value="">{t("section")}</option>
                  {sections.data?.results.map((item) => <option key={item.id} value={item.id}>{item.class_name} · {item.name}</option>)}
                </select>
                <button className={action} disabled={save.isPending}>{t("submitApplication")}</button>
              </form>
            </>
          )}
          {selected.stage === "applied" && selected.application_id && (
            <div className="mt-3 flex gap-2">
              <button className={action} disabled={save.isPending} onClick={() => save.mutate({ path: `applications/${selected.application_id}/decision/`, values: { accepted: true } })}>{t("accept")}</button>
              <button className={control} disabled={save.isPending} onClick={() => save.mutate({ path: `applications/${selected.application_id}/decision/`, values: { accepted: false } })}>{t("decline")}</button>
            </div>
          )}
          {selected.stage === "accepted" && selected.application_id && (
            <form className="mt-3 grid gap-3" onSubmit={(event) => {
              const values = formValues(event);
              const { first_name, last_name, email, phone, district_id, palika, ward } = values;
              const guardian = email || phone ? { first_name, last_name, email, phone } : undefined;
              const address = district_id || palika || ward ? { district_id: Number(district_id), palika, ward: Number(ward) } : undefined;
              save.mutate({ path: `applications/${selected.application_id}/admit/`, values: { guardian, address } });
            }}>
              <fieldset className="grid gap-2 md:grid-cols-2">
                <legend>{t("guardians")}</legend>
                <label>{t("first_name")}<input name="first_name" className={control} maxLength={100} /></label>
                <label>{t("last_name")}<input name="last_name" className={control} maxLength={100} /></label>
                <label>{t("email")}<input name="email" className={control} type="email" /></label>
                <label>{t("phone")}<input name="phone" className={control} type="tel" maxLength={16} /></label>
              </fieldset>
              {districts.data?.length ? <fieldset className="grid gap-2 md:grid-cols-3">
                <legend>{t("admissionAddress")}</legend>
                <label>{t("admissionDistrict")}
                  <select name="district_id" className={control}>
                    <option value="">{t("unspecified")}</option>
                    {districts.data.map((district) => <option key={district.id} value={district.id}>{district.name}</option>)}
                  </select>
                </label>
                <label>{t("admissionMunicipality")}<input name="palika" className={control} maxLength={150} /></label>
                <label>{t("admissionWard")}<input name="ward" className={control} type="number" min="1" max="32767" /></label>
              </fieldset> : null}
              <button className={action} disabled={save.isPending}>{t("admit")}</button>
            </form>
          )}
        </article>
      )}
      {(inquiries.isError || save.isError) && <p role="alert" className="mt-4 text-red-700">{t("requestFailed")}</p>}
    </section>
  );
}

function Students({ request, rootRequest, download }: { request: RequestApi; rootRequest: RequestApi; download?: (path: string, data: unknown) => Promise<Blob> }) {
  const { t } = useTranslation();
  const [term, setTerm] = useState("");
  const [status, setStatus] = useState("");
  const [student, setStudent] = useState<Student | null>(null);
  const [departure, setDeparture] = useState("");
  const departureMutation = useMutation({
    mutationFn: ({ id, status }: { id: string; status: string }) => request<Student>(`students/${id}/departure/`, { status }),
    onSuccess: (updated) => { setStudent(updated); setDeparture(""); void students.refetch(); },
  });
  const [tab, setTab] = useState<"profile" | "guardians" | "documents" | "attendance" | "fees">("profile");
  const students = useQuery({
    queryKey: ["school", "students", term, status],
    queryFn: () => request<Page<Student>>(`students/?${new URLSearchParams({ q: term, status })}`),
    retry: false,
  });
  const related = useQuery({
    queryKey: ["school", "student", student?.id, tab],
    queryFn: () => request<{ id: string; title?: string; first_name?: string; last_name?: string }[]>(`students/${student?.id}/${tab}/`),
    enabled: Boolean(student) && tab === "guardians",
    retry: false,
  });

  if (student) return (
    <section className="rounded-lg border border-border bg-background p-5">
      <button className={control} onClick={() => { setStudent(null); setDeparture(""); departureMutation.reset(); }}>{t("back")}</button>
      <h2 className="mt-4 text-xl font-semibold">{student.first_name} {student.last_name}</h2>
      <div className="my-4 flex flex-wrap gap-2">
        {(["profile", "guardians", "documents", "attendance", "fees"] as const).map((item) => (
          <button key={item} className={control} aria-pressed={tab === item} onClick={() => setTab(item)}>{t(item)}</button>
        ))}
      </div>
      {tab === "profile" && <dl className="grid grid-cols-2 gap-2 text-sm"><dt>{t("admissionNumber")}</dt><dd>{student.number}</dd><dt>{t("dob")}</dt><dd>{student.dob || t("unspecified")}</dd><dt>{t("status")}</dt><dd>{t(`student_${student.status}`)}</dd>{student.school_email && <><dt>{t("schoolIdentity")}</dt><dd className="break-all">{student.school_email}</dd></>}</dl>}
      {tab === "profile" && student.status === "active" && (
        <form className="my-4 flex flex-wrap items-end gap-2" onSubmit={(event) => {
          event.preventDefault();
          if (departure) departureMutation.mutate({ id: student.id, status: departure });
        }}>
          <label>{t("schoolDeparture")}
            <select className={control} value={departure} onChange={(event) => setDeparture(event.target.value)} required>
              <option value="">{t("unspecified")}</option>
              {["transferred", "graduated", "dropped"].map((item) => <option key={item} value={item}>{t(`student_${item}`)}</option>)}
            </select>
          </label>
          <button className={control} disabled={!departure || departureMutation.isPending}>{t("schoolDepartureConfirm")}</button>
          {departureMutation.isError && <p role="alert">{t("requestFailed")}</p>}
        </form>
      )}
      {tab === "documents" && <Suspense fallback={<p role="status">{t("loading")}</p>}><StudentDocuments student={student.id} request={rootRequest} /></Suspense>}
      {tab === "guardians" && (
        related.isError ? <p role="alert">{t("requestFailed")}</p> : related.data?.length
          ? <ul>{related.data.map((item) => <li key={item.id}>{item.title || `${item.first_name} ${item.last_name}`}</li>)}</ul>
          : <p>{t("emptyRecords")}</p>
      )}
      {(tab === "profile" || tab === "attendance" || tab === "fees") && (
        <Suspense fallback={<p role="status">{t("loading")}</p>}><StudentRecordPanel student={student.id} tab={tab} request={request} download={download} /></Suspense>
      )}
    </section>
  );

  return (
    <section className="rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("students")}</h2>
      <div className="my-4 flex flex-wrap gap-2">
        <input aria-label={t("searchPeople")} placeholder={t("searchPeople")} className={control} value={term} onChange={(event) => setTerm(event.target.value)} />
        <select aria-label={t("status")} className={control} value={status} onChange={(event) => setStatus(event.target.value)}>
          <option value="">{t("allStatuses")}</option>
          {["active", "transferred", "graduated", "dropped"].map((item) => <option key={item} value={item}>{t(`student_${item}`)}</option>)}
        </select>
      </div>
      {students.isError && <p role="alert">{t("requestFailed")}</p>}
      {students.isSuccess && (
        students.data.results.length
          ? <ul className="divide-y divide-border">{students.data.results.map((row) => (
              <li key={row.id} className="flex justify-between gap-3 py-3">
                <button className="text-primary underline" onClick={() => { setStudent(row); setTab("profile"); }}>{row.first_name} {row.last_name}</button>
                <span className="text-sm">{row.number}</span>
              </li>
            ))}</ul>
          : <p>{t("emptyRecords")}</p>
      )}
    </section>
  );
}

export const schoolPages = ["students", "admissions", "academicSetup", "attendance", "fees", "exams", "finance", "teacherTools", "schoolIdentity", "schoolDirectory", "cameraRegistry", "gateDesk", "questionBank", "workspacePreview"] as const;
export type SchoolPage = typeof schoolPages[number];

export function School({
  request,
  download,
  page,
  setPage,
  pages = schoolPages,
}: {
  request: RequestApi;
  page: SchoolPage;
  pages?: readonly SchoolPage[];
  setPage: (page: SchoolPage) => void;
  download?: (path: string, data: unknown, method?: string) => Promise<Blob>;
}) {
  const { t } = useTranslation();
  const schoolRequest: RequestApi = (path, data, method) => request(`school/${path}`, data, method);
  return (
    <div>
      <nav className="mb-5 flex flex-wrap gap-2" aria-label={t("school")}>
        {pages.map((item) => (
          <button key={item} className={control} aria-pressed={page === item} onClick={() => setPage(item)}>{t(item)}</button>
        ))}
      </nav>
      {page === "students" && <Students request={schoolRequest} rootRequest={request} download={download} />}
      {page === "admissions" && <AdmissionPipeline request={schoolRequest} rootRequest={request} />}
      {page === "academicSetup" && <YearSetup request={schoolRequest} />}
      {page === "attendance" && <AttendanceBoard request={request} />}
      {page === "fees" && (
        <>
          <CollectionCounter request={request} />
          <MonthlyBillingAdmin request={request} />
        </>
      )}
      {page === "exams" && <ExamsBoard request={request} />}
      {page === "finance" && <FinanceDesk request={request} download={download} />}
      {page === "schoolDirectory" && <Suspense fallback={<p role="status">{t("loading")}</p>}><SchoolDirectory request={request} download={download} /></Suspense>}
      {page === "workspacePreview" && <Suspense fallback={<p role="status">{t("loading")}</p>}><WorkspacePreview request={request} /></Suspense>}
      {page === "questionBank" && <Suspense fallback={<p role="status">{t("loading")}</p>}><QuestionBank request={request} download={download} /></Suspense>}
      {page === "gateDesk" && <Suspense fallback={<p role="status">{t("loading")}</p>}><GateDesk request={request} /></Suspense>}
      {page === "cameraRegistry" && <Suspense fallback={<p role="status">{t("loading")}</p>}><CameraRegistry request={request} /></Suspense>}
      {page === "schoolIdentity" && <Suspense fallback={<p role="status">{t("loading")}</p>}><SchoolIdentity request={schoolRequest} /></Suspense>}
      {page === "teacherTools" && <TeacherTools request={request} />}
    </div>
  );
}
