import { AssistantChat, DemoRolePicker, type AssistantAnswer } from "@sansar/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type Tokens } from "./api";
import { control } from "./controls";
import { People } from "./People";
import { PilotConsole } from "./PilotConsole";
import { School, schoolPages, type SchoolPage } from "./School";
import { SignIn } from "./SignIn";
import { useSession } from "./useSession";

export default function App() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "ne" ? "ne" : "en";
  const title = t("product");
  const connection = useSession();
  const [queryClient] = useState(() => new QueryClient());
  const [screen, setScreen] = useState<"people" | "school" | "pilotTools" | "assistant">("school");
  const [schoolPage, setSchoolPage] = useState<SchoolPage>("students");

  const demoEnabled = import.meta.env.VITE_DEMO_ROLE_SWITCHER === "true";
  const demoRole = connection.session?.demoRole;
  const pages = demoRole === "teacher"
    ? (["attendance", "exams", "teacherTools"] as const)
    : schoolPages;
  const navigation = demoRole === "teacher"
    ? (["school", "assistant"] as const)
    : demoRole === "admin"
      ? (["school", "people", "assistant"] as const)
      : (["school", "people", "pilotTools", "assistant"] as const);

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = title;
  }, [language, title]);

  return (
    <QueryClientProvider client={queryClient}>
      <div className="min-h-screen bg-muted md:grid md:grid-cols-[16rem_1fr]">
        <aside className="bg-[#0F172A] px-6 py-5 text-slate-50 md:py-9">
          <p className="text-xl font-semibold tracking-tight">{title}</p>
          {connection.session && (
            <nav aria-label={t("workspace")} className="mt-5 flex gap-3 md:flex-col">
              {navigation.map((item) => (
                <button key={item} type="button" className="rounded-md px-3 py-2 text-left text-sm aria-pressed:bg-white/20" aria-pressed={screen === item} onClick={() => setScreen(item)}>
                  {t(item)}
                </button>
              ))}
            </nav>
          )}
        </aside>
        <div className="min-w-0">
          <header className="flex flex-wrap items-center justify-between gap-3 border-b border-border bg-background px-6 py-4">
            <p className="font-medium">{t("workspace")}</p>
            <div className="flex flex-wrap items-center gap-3">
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
              {connection.session && (
                <button type="button" className={control} onClick={() => { queryClient.clear(); connection.update(null); }}>{t("signOut")}</button>
              )}
            </div>
          </header>
          <main className="mx-auto max-w-5xl px-5 py-10">
            {connection.session
              ? screen === "people" ? <People request={connection.request} />
                : screen === "pilotTools" ? <PilotConsole request={connection.request} download={connection.download} />
                  : screen === "assistant" ? (
                    <AssistantChat
                      labels={{
                        title: t("assistant"), intro: t("assistantIntro"), question: t("assistantQuestion"),
                        send: t("assistantSend"), thinking: t("assistantThinking"), clear: t("assistantClear"),
                        failed: t("requestFailed"), open: t("assistantOpen"),
                      }}
                      suggestions={["attendance", "collection", "exam"].map((topic) => t(`assistantPrompt_${topic}`))}
                      ask={(question) => connection.request<AssistantAnswer>("assistant/ask/", { question, surface: "workspace" })}
                      describe={(answer) => t(`assistantAnswer_${answer.topic}`, { defaultValue: t("assistantAnswer_unresolved") })}
                      open={(destination) => {
                        if (destination === "pilotTools" && navigation.some((item) => item === "pilotTools")) setScreen("pilotTools");
                        const page = pages.find((item) => item === destination);
                        if (page) { setSchoolPage(page); setScreen("school"); }
                      }}
                    />
                  ) : <School request={connection.request} download={connection.download} page={schoolPage} setPage={setSchoolPage} pages={pages} />
              : <div className="grid gap-5">
                {demoEnabled && (
                  <DemoRolePicker
                    roles={["parent", "student", "teacher", "admin", "super_admin"] as const}
                    title={t("demoTitle")} label={t("demoRole")} submitLabel={t("demoEnter")}
                    pendingLabel={t("demoPending")} failureLabel={t("demoFailed")}
                    describe={(role) => t(`demoRole_${role}`)}
                    enter={async (role) => {
                      if (role === "parent" || role === "student") {
                        const portal = new URL(import.meta.env.VITE_DEMO_PORTAL_URL || "http://localhost:5174");
                        portal.hash = `demo-${role}`;
                        window.location.assign(portal);
                        return;
                      }
                      const tokens = await api<Tokens>("demo/switch-role/", "demo-school", undefined, { role });
                      queryClient.clear();
                      setScreen("school");
                      setSchoolPage(role === "teacher" ? "teacherTools" : "students");
                      connection.update({ ...tokens, tenant: "demo-school", demoRole: role });
                    }}
                  />
                )}
                <SignIn onSignIn={(session) => {
                  queryClient.clear();
                  setScreen("school");
                  setSchoolPage("students");
                  connection.update(session);
                }} />
              </div>}
          </main>
        </div>
      </div>
    </QueryClientProvider>
  );
}
