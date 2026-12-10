import { useEffect, useState, type FormEvent } from "react";

type Limits = { limit_tokens: string | null; effective_limit_tokens: string | null; school_ceiling_tokens?: string };
type Labels = {
  heading: string; limit: string; help: string; effective: string; unlimited: string;
  loading: string; save: string; saved: string; error: string;
  ceiling?: string;
};

export function DailyLimitForm({ path, request, labels, format, control }: {
  path: string;
  request: <T>(path: string, data?: unknown) => Promise<T>;
  labels: Labels;
  format: (amount: string) => string;
  control?: string;
}) {
  const [limits, setLimits] = useState<Limits>();
  const [pending, setPending] = useState(false);
  const [status, setStatus] = useState<"error" | "saved">();

  useEffect(() => {
    let active = true;
    void request<Limits>(path).then((value) => { if (active) setLimits(value); })
      .catch(() => { if (active) setStatus("error"); });
    return () => { active = false; };
  }, [path, request]);

  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get("limit") ?? "")
      .trim().replace(/[०-९]/g, (digit) => String(digit.charCodeAt(0) - "०".charCodeAt(0)));
    setPending(true);
    setStatus(undefined);
    try {
      setLimits(await request<Limits>(path, { limit_tokens: value === "" ? null : value }));
      setStatus("saved");
    } catch {
      setStatus("error");
    } finally {
      setPending(false);
    }
  }

  return <section className="grid gap-2">
    <h3 className="font-semibold">{labels.heading}</h3>
    {!limits && status !== "error" && <p role="status">{labels.loading}</p>}
    {limits && <>
      {labels.ceiling && limits.school_ceiling_tokens !== undefined && <p>{labels.ceiling} · {format(limits.school_ceiling_tokens)}</p>}
      <p>{labels.effective} · {limits.effective_limit_tokens === null ? labels.unlimited : format(limits.effective_limit_tokens)}</p>
      <form key={limits.limit_tokens ?? ""} onSubmit={save} className="grid gap-2">
        <label className="grid gap-1">{labels.limit}
          <input className={control} name="limit" inputMode="numeric" pattern="[0-9०-९]+" maxLength={19}
            defaultValue={limits.limit_tokens ?? ""} disabled={pending} />
        </label>
        <p>{labels.help}</p>
        <button className={control} disabled={pending}>{labels.save}</button>
      </form>
    </>}
    {status === "saved" && <p role="status">{labels.saved}</p>}
    {status === "error" && <p role="alert">{labels.error}</p>}
  </section>;
}
