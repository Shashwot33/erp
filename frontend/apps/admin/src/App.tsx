import { useEffect } from "react";
import { useTranslation } from "react-i18next";

import { cn } from "@/lib/utils";

const control =
  "rounded-md border border-border bg-background px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-primary";

export default function App() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "ne" ? "ne" : "en";
  const title = t("product");

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = title;
  }, [language, title]);

  return (
    <div className="min-h-screen bg-muted md:grid md:grid-cols-[16rem_1fr]">
      <aside className="bg-primary px-6 py-5 text-primary-foreground md:py-9">
        <p className="text-xl font-semibold tracking-tight">{title}</p>
      </aside>
      <div>
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-background px-6 py-4">
          <p className="font-medium">{t("workspace")}</p>
          <label className="flex items-center gap-2 text-sm">
            {t("language")}
            <select
              className={control}
              value={language}
              onChange={(event) => {
                const next = event.currentTarget.value;
                localStorage.setItem("sansar-language", next);
                void i18n.changeLanguage(next);
              }}
            >
              <option lang="en" value="en">{t("english")}</option>
              <option lang="ne" value="ne">{t("nepali")}</option>
            </select>
          </label>
        </header>
        <main className="mx-auto max-w-lg px-5 py-12 md:py-24">
          <section aria-labelledby="sign-in" className="rounded-lg border border-border bg-background p-7 shadow-sm">
            <h1 id="sign-in" className="text-2xl font-semibold">{t("signIn")}</h1>
            <p className="mt-2 text-sm text-muted-foreground">{t("unavailable")}</p>
            <fieldset disabled className="mt-6 grid gap-4">
              <label className="grid gap-2 text-sm font-medium">
                {t("account")}
                <input className={cn(control, "bg-muted")} autoComplete="username" />
              </label>
              <label className="grid gap-2 text-sm font-medium">
                {t("password")}
                <input className={cn(control, "bg-muted")} type="password" autoComplete="current-password" />
              </label>
            </fieldset>
          </section>
        </main>
      </div>
    </div>
  );
}
