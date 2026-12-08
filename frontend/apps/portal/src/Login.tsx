import { useState, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { rpc, type Account, type Tokens } from "./api";

export function Login({ onLogin }: { onLogin: (account: Account) => void }) {
  const { t } = useTranslation();
  const [tenant, setTenant] = useState("");
  const [challenge, setChallenge] = useState("");
  const [factor, setFactor] = useState<"sms" | "totp">("sms");
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const slug = tenant.trim().toLowerCase();
    setBusy(true);
    setError(false);
    try {
      if (!challenge) {
        const result = await rpc<{ challenge: string }>("auth/otp/request/", slug, undefined, {
          phone: String(form.get("phone") ?? "").trim(),
        });
        setChallenge(result.challenge);
      } else {
        const path = factor === "sms" ? "auth/otp/verify/" : "auth/totp/login/";
        const result = await rpc<Tokens | { challenge: string; factor: "totp" }>(path, slug, undefined, {
          challenge, code: String(form.get("code") ?? "").trim(), device: t("portal"),
        });
        if ("challenge" in result) { setChallenge(result.challenge); setFactor("totp"); }
        else onLogin({ ...result, tenant: slug, namespace: crypto.randomUUID() });
      }
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="panel narrow">
      <h1>{t("signIn")}</h1>
      <form onSubmit={(event) => void submit(event)}>
        {challenge ? (
          <label>{t(factor === "totp" ? "authCode" : "smsCode")}
            <input name="code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" required />
          </label>
        ) : (
          <>
            <label>{t("tenant")}<input autoComplete="organization" value={tenant} onChange={(event) => setTenant(event.target.value)} /></label>
            <label>{t("phone")}<input name="phone" type="tel" pattern="\+[1-9][0-9]{7,14}" autoComplete="tel" placeholder="+977" required /></label>
          </>
        )}
        <button className="action" disabled={busy}>{t(challenge ? "verify" : "sendCode")}</button>
        {challenge && <button type="button" onClick={() => { setChallenge(""); setFactor("sms"); setError(false); }}>{t("startAgain")}</button>}
        {error && <p className="error" role="alert">{t("requestFailed")}</p>}
      </form>
    </section>
  );
}
