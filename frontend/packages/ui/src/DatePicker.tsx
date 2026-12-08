import * as React from "react";

export type Calendar = "AD" | "BS";
export type Conversion = { ad: string; bs: string; preferred_calendar: Calendar };
type DatePickerProps = {
  label: string;
  calendarLabel: string;
  invalidDate: string;
  value: string;
  initialCalendar?: Calendar;
  initialBs?: string;
  onChange: (ad: string) => void;
  onValidityChange?: (valid: boolean) => void;
  convert: (value: string, source: Calendar) => Promise<Conversion>;
};

export function DatePicker({
  label,
  calendarLabel,
  invalidDate,
  value,
  initialCalendar = "AD",
  initialBs = "",
  onChange,
  onValidityChange,
  convert,
}: DatePickerProps) {
  const [calendar, setCalendar] = React.useState<Calendar>(initialCalendar);
  const [bs, setBs] = React.useState(initialBs);
  const [error, setError] = React.useState(false);
  const [busy, setBusy] = React.useState(false);
  const inputId = React.useId();
  const requestId = React.useRef(0);

  async function switchCalendar(next: Calendar) {
    requestId.current += 1;
    setError(false);
    setBusy(false);
    if (next === "AD") {
      setCalendar(next);
      onValidityChange?.(true);
      return;
    }
    const id = requestId.current;
    try {
      if (value) {
        setBusy(true);
        onValidityChange?.(false);
        const result = await convert(value, "AD");
        if (id !== requestId.current) return;
        setBs(result.bs);
      } else {
        setBs("");
      }
      setCalendar(next);
    } catch {
      if (id === requestId.current) setError(true);
    } finally {
      if (id === requestId.current) {
        setBusy(false);
        onValidityChange?.(true);
      }
    }
  }

  async function changeBs(input: string) {
    const id = ++requestId.current;
    setBs(input);
    setError(false);
    if (!input) {
      onChange("");
      onValidityChange?.(true);
      setBusy(false);
      return;
    }
    onValidityChange?.(false);
    if (!/^\d{4}-\d{2}-\d{2}$/.test(input)) {
      setError(true);
      setBusy(false);
      return;
    }
    setBusy(true);
    try {
      const result = await convert(input, "BS");
      if (id !== requestId.current) return;
      onChange(result.ad);
      onValidityChange?.(true);
    } catch {
      if (id === requestId.current) setError(true);
    } finally {
      if (id === requestId.current) setBusy(false);
    }
  }

  return (
    <div className="grid gap-2 text-sm" aria-busy={busy}>
      <label htmlFor={inputId}>{label}</label>
      <div className="flex flex-wrap gap-2">
        <input
          id={inputId}
          className="min-w-0 flex-1 rounded-md border border-border px-3 py-2"
          type={calendar === "AD" ? "date" : "text"}
          inputMode={calendar === "BS" ? "numeric" : undefined}
          placeholder={calendar === "BS" ? "YYYY-MM-DD" : undefined}
          value={calendar === "AD" ? value : bs}
          aria-invalid={error}
          onChange={(event) => {
            if (calendar === "AD") onChange(event.target.value);
            else void changeBs(event.target.value);
          }}
        />
        <select
          aria-label={calendarLabel}
          className="rounded-md border border-border px-3 py-2"
          value={calendar}
          onChange={(event) => void switchCalendar(event.target.value as Calendar)}
        >
          <option value="AD">AD</option>
          <option value="BS">BS</option>
        </select>
      </div>
      {error && <p role="alert" className="text-red-700">{invalidDate}</p>}
    </div>
  );
}
