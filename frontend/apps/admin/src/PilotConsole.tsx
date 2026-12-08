import { useMutation } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

type Download = (path: string, data: unknown, method?: string) => Promise<Blob>;
type Issue = { row: number; messages: string[] };
type ImportReport = { valid_rows: number; applied: number; errors: Issue[] };
const imports = ["students", "guardians", "staff", "opening_balances"] as const;

function values(event: FormEvent<HTMLFormElement>) {
  event.preventDefault();
  return Object.fromEntries(new FormData(event.currentTarget));
}

export function PilotConsole({ request, download }: { request: RequestApi; download: Download }) {
  const { t } = useTranslation();
  const [panel, setPanel] = useState<"onboard" | "import">("import");
  const [step, setStep] = useState(0);
  const [school, setSchool] = useState<Record<string, FormDataEntryValue>>({});
  const [kind, setKind] = useState<typeof imports[number]>("students");
  const onboard = useMutation({
    mutationFn: (input: Record<string, FormDataEntryValue>) => {
      const fee_heads = String(input.fee_heads || "").split("\n").filter((line) => line.trim()).map((line) => {
        const [name, amount, extra] = line.split(",");
        if (extra !== undefined || !name?.trim() || !amount?.trim() || !/^\d+$/.test(amount.trim())) throw new Error("Invalid fee row");
        const paisa = Number(amount.trim());
        if (!Number.isSafeInteger(paisa)) throw new Error("Invalid fee amount");
        return { name: name.trim(), amount: paisa };
      });
      const bands: unknown = JSON.parse(String(input.bands));
      const body = {
        ...school,
        features: ["attendance", "fees", "exams", "portal", "assistant"].filter((feature) => input[feature]),
        academic_year: {
          name: input.year_name, starts_on: input.starts_on, ends_on: input.ends_on,
          calendar: input.calendar, active: true,
        },
        fee_heads, sms_credit: Number(input.sms_credit || 0),
        grade_policy: {
          code: input.grade_code, name: input.grade_name, score_mode: input.score_mode,
          rank_method: input.rank_method, bands,
        },
      };
      return request<{ id: string }>("pilot/onboard/", body);
    },
    onSuccess: () => { setSchool({}); setStep(2); },
  });
  const runImport = useMutation({
    mutationFn: (form: FormData) => request<ImportReport>("pilot/imports/", form),
  });
  const template = useMutation({
    mutationFn: ({ kind, type }: { kind: typeof imports[number]; type: "csv" | "xlsx" }) =>
      download(`pilot/imports/${kind}/template/?file_type=${type}`, undefined, "GET"),
    onSuccess: (blob, { kind, type }) => {
      const reference = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.download = `${kind}.${type}`;
      link.href = reference;
      link.click();
      window.setTimeout(() => URL.revokeObjectURL(reference), 1000);
    },
  });

  return <section className="rounded-lg border border-border bg-background p-5">
    <h2 className="text-xl font-semibold">{t("pilotTools")}</h2>
    <nav aria-label={t("pilotTools")} className="my-4 flex gap-2">
      <button className={control} aria-pressed={panel === "import"} onClick={() => setPanel("import")}>{t("pilotImport")}</button>
      <button className={control} aria-pressed={panel === "onboard"} onClick={() => setPanel("onboard")}>{t("pilotOnboard")}</button>
    </nav>
    {panel === "import" ? (
      <form className="grid max-w-xl gap-3" onSubmit={(event) => {
        event.preventDefault();
        const data = new FormData(event.currentTarget);
        data.set("kind", kind);
        data.set("dry_run", String(!data.has("apply")));
        runImport.mutate(data);
      }}>
        <label className="grid gap-2">{t("pilotImport")}
          <select className={control} value={kind} onChange={(event) => setKind(event.target.value as typeof kind)}>
            {imports.map((item) => <option key={item} value={item}>{t(`pilot_${item}`)}</option>)}
          </select>
        </label>
        <div className="flex flex-wrap gap-2">
          {(["csv", "xlsx"] as const).map((type) => (
            <button key={type} type="button" className={control} onClick={() => template.mutate({ kind, type })} disabled={template.isPending}>
              {t("downloadTemplateFormat", { format: type.toUpperCase() })}
            </button>
          ))}
        </div>
        <label className="grid gap-2">{t("attachment")}<input className={control} type="file" name="file" accept=".csv,.xlsx" required /></label>
        <label className="flex items-center gap-2"><input type="checkbox" name="apply" />{t("applyImport")}</label>
        <button className={action} disabled={runImport.isPending}>{t("pilotImport")}</button>
        {runImport.data && <div role="status">
          <p>{t("importCounts", { valid: runImport.data.valid_rows, applied: runImport.data.applied })}</p>
          <ul>{runImport.data.errors.map((error) => <li key={error.row}>{t("importRow", { row: error.row })} · {error.messages.join(" ")}</li>)}</ul>
        </div>}
        {(runImport.isError || template.isError) && <p role="alert">{t("requestFailed")}</p>}
      </form>
    ) : step === 0 ? (
      <form className="grid max-w-xl gap-3" onSubmit={(event) => { setSchool(values(event)); setStep(1); }}>
        <label className="grid gap-2">{t("schoolName")}<input className={control} name="name" required /></label>
        <label className="grid gap-2">{t("tenant")}<input className={control} name="slug" pattern="[a-z0-9]+(-[a-z0-9]+)*" required /></label>
        <label className="grid gap-2">{t("plan")}<input className={control} name="plan" defaultValue="pilot" required /></label>
        <label className="grid gap-2">{t("owner")}<input className={control} name="owner_name" required /></label>
        <label className="grid gap-2">{t("ownerEmail")}<input className={control} type="email" name="owner_email" required /></label>
        <label className="grid gap-2">{t("password")}<input className={control} type="password" name="owner_password" minLength={12} autoComplete="new-password" required /></label>
        <button className={action}>{t("next")}</button>
      </form>
    ) : step === 1 ? (
      <form className="grid max-w-2xl gap-3" onSubmit={(event) => onboard.mutate(values(event))}>
        <label className="grid gap-2">{t("academicYear")}<input className={control} name="year_name" required /></label>
        <label className="grid gap-2">{t("startsOn")}<input className={control} name="starts_on" type="date" required /></label>
        <label className="grid gap-2">{t("endsOn")}<input className={control} name="ends_on" type="date" required /></label>
        <label className="grid gap-2">{t("calendar")}<select className={control} name="calendar"><option>BS</option><option>AD</option></select></label>
        <fieldset className="flex flex-wrap gap-3"><legend>{t("features")}</legend>
          {(["attendance", "fees", "exams", "portal", "assistant"] as const).map((item) => (
            <label className="flex items-center gap-2" key={item}><input type="checkbox" name={item} defaultChecked />{t(item)}</label>
          ))}
        </fieldset>
        <label className="grid gap-2">{t("feeHeadsCsv")}<textarea className={control} name="fee_heads" /></label>
        <label className="grid gap-2">{t("smsCredit")}<input className={control} type="number" name="sms_credit" min="0" defaultValue="0" /></label>
        <label className="grid gap-2">{t("gradeCode")}<input className={control} name="grade_code" required /></label>
        <label className="grid gap-2">{t("gradeScheme")}<input className={control} name="grade_name" required /></label>
        <label className="grid gap-2">{t("scoreMode")}<select className={control} name="score_mode"><option value="percentage">{t("percentage")}</option><option value="gpa">GPA</option></select></label>
        <label className="grid gap-2">{t("rankMethod")}<select className={control} name="rank_method"><option value="competition">{t("rankCompetition")}</option><option value="dense">{t("rankDense")}</option></select></label>
        <label className="grid gap-2">{t("gradeBands")}<textarea className={control} name="bands" required placeholder={'[{"minimum":0,"maximum":10000,"grade":"EXAMPLE","points":0}]'} /></label>
        <div className="flex gap-2"><button className={control} type="button" onClick={() => { setSchool({}); setStep(0); }}>{t("back")}</button>
          <button className={action} disabled={onboard.isPending}>{t("pilotOnboard")}</button></div>
        {onboard.isError && <p role="alert">{t("requestFailed")}</p>}
      </form>
    ) : <p role="status">{t("tenantCreated")}</p>}
  </section>;
}
