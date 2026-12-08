import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { api, type Session, type Tokens } from "./api";
import { action, control } from "./controls";

export function SignIn({ onSignIn }: { onSignIn: (session: Session) => void }) {
  const { t } = useTranslation();
  const [tenant, setTenant] = useState("");
  const [challenge, setChallenge] = useState("");
  const [enrollmentUri, setEnrollmentUri] = useState("");
  const [pending, setPending] = useState(false);
  const [error, setError] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setError(false);
    const data = new FormData(event.currentTarget);
    const slug = tenant.trim().toLowerCase();
    try {
      const result = challenge
        ? await api<Tokens>(enrollmentUri ? "auth/totp/enroll/" : "auth/totp/login/", slug, undefined, {
            challenge, code: data.get("code"),
          })
        : await api<Tokens | { challenge: string; uri?: string }>("auth/login/", slug, undefined, {
            identifier: data.get("identifier"), password: data.get("password"),
            enroll_totp: data.has("enroll_totp"),
          });
      if ("challenge" in result) {
        setChallenge(result.challenge);
        setEnrollmentUri(result.uri ?? "");
      }
      else onSignIn({ ...result, tenant: slug });
    } catch {
      setError(true);
    } finally {
      setPending(false);
    }
  }

  return (
    <section aria-labelledby="sign-in" className="mx-auto max-w-lg rounded-lg border border-border bg-background p-7 shadow-sm">
      <h1 id="sign-in" className="text-2xl font-semibold">{t("signIn")}</h1>
      <form className="mt-6 grid gap-4" onSubmit={submit}>
        {challenge ? (
          <>
            {enrollmentUri && (
              <div className="grid gap-2 text-sm">
                <p>{t("totpSetupRequired")}</p>
                <a className="text-primary underline" href={enrollmentUri}>{t("openAuthenticator")}</a>
                <label className="grid gap-1">
                  {t("setupKey")}
                  <input className={control} value={new URL(enrollmentUri).searchParams.get("secret") ?? ""} readOnly />
                </label>
              </div>
            )}
            <label className="grid gap-2 text-sm font-medium">
              {t("authCode")}
              <input name="code" className={control} inputMode="numeric" pattern="[0-9]{6}" autoComplete="one-time-code" required />
            </label>
          </>
        ) : (
          <>
            <label className="grid gap-2 text-sm font-medium">
              {t("tenant")}
              <input name="tenant" value={tenant} onChange={(event) => setTenant(event.target.value)} className={control} autoComplete="organization" />
            </label>
            <label className="grid gap-2 text-sm font-medium">
              {t("account")}
              <input name="identifier" className={control} autoComplete="username" required />
            </label>
            <label className="grid gap-2 text-sm font-medium">
              {t("password")}
              <input name="password" className={control} type="password" autoComplete="current-password" required />
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input type="checkbox" name="enroll_totp" />{t("enableTotp")}
            </label>
          </>
        )}
        {error && <p role="alert" className="text-sm text-red-700">{t("signInError")}</p>}
        <button className={action} disabled={pending}>{challenge ? t("verify") : t("signIn")}</button>
        {challenge && <button type="button" className={control} onClick={() => { setChallenge(""); setEnrollmentUri(""); setError(false); }}>{t("back")}</button>}
      </form>
    </section>
  );
}
