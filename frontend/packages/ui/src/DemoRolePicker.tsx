import { useState, type FormEvent } from "react";

export function DemoRolePicker<Role extends string>({
  roles, title, label, submitLabel, pendingLabel, failureLabel, describe, enter, rememberKey,
}: {
  roles: readonly Role[];
  rememberKey?: string;
  title: string;
  label: string;
  submitLabel: string;
  pendingLabel: string;
  failureLabel: string;
  describe: (role: Role) => string;
  enter: (role: Role) => Promise<void>;
}) {
  const [selected, setSelected] = useState<Role>(() => {
    const previous = rememberKey && localStorage.getItem(rememberKey);
    return roles.find((role) => role === previous) ?? roles[0];
  });
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setFailed(false);
    try {
      if (rememberKey) localStorage.setItem(rememberKey, selected);
      await enter(selected);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <section className="assistant-chat" aria-label={title}>
      <h2>{title}</h2>
      <form className="assistant-form" onSubmit={(event) => void submit(event)}>
        <label>{label}<select value={selected} onChange={(event) => {
          const role = roles.find((entry) => entry === event.currentTarget.value);
          if (role) setSelected(role);
        }}>
          {roles.map((role) => <option value={role} key={role}>{describe(role)}</option>)}
        </select></label>
        <button className="assistant-send" type="submit" disabled={pending}>{pending ? pendingLabel : submitLabel}</button>
      </form>
      {failed && <p role="alert">{failureLabel}</p>}
    </section>
  );
}
