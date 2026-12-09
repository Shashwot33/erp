import { useState, type FormEvent } from "react";

export function DemoRolePicker<Role extends string>({
  roles, title, label, submitLabel, pendingLabel, failureLabel, describe, enter, rememberKey, autoEnter = false,
}: {
  roles: readonly Role[];
  rememberKey?: string;
  autoEnter?: boolean;
  title: string;
  label: string;
  submitLabel: string;
  pendingLabel: string;
  failureLabel: string;
  describe: (role: Role) => string;
  enter: (role: Role) => Promise<void>;
}) {
  const [selected, setSelected] = useState<Role | "">(() => {
    if (autoEnter) return "";
    const previous = rememberKey && localStorage.getItem(rememberKey);
    return roles.find((role) => role === previous) ?? roles[0];
  });
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);

  async function openRole(role: Role) {
    setPending(true);
    setFailed(false);
    try {
      if (rememberKey) localStorage.setItem(rememberKey, role);
      await enter(role);
    } catch {
      setFailed(true);
    } finally {
      setPending(false);
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (selected) void openRole(selected);
  }

  return (
    <section className="assistant-chat" aria-label={title}>
      <h2>{title}</h2>
      <form className="assistant-form" onSubmit={(event) => void submit(event)}>
        <label>{label}<select value={selected} disabled={pending} onChange={(event) => {
          const role = roles.find((entry) => entry === event.currentTarget.value);
          if (role) {
            setSelected(role);
            if (autoEnter) void openRole(role);
          }
        }}>
          {autoEnter && <option value="" disabled>{label}</option>}
          {roles.map((role) => <option value={role} key={role}>{describe(role)}</option>)}
        </select></label>
        {(!autoEnter || failed) && <button className="assistant-send" type="submit" disabled={pending}>{pending ? pendingLabel : submitLabel}</button>}
        {autoEnter && pending && <span role="status">{pendingLabel}</span>}
      </form>
      {failed && <p role="alert">{failureLabel}</p>}
    </section>
  );
}
