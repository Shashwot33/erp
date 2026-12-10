import { AssistantChat, demoRoles, DemoRolePicker, type StaffDemoRole, ThemePicker, type AssistantAnswer } from "@sansar/ui";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { useCallback, useEffect, useState } from "react";
import { useTranslation } from "react-i18next";

import { api, type Tokens } from "./api";
import { CanteenPos } from "./CanteenPos";
import { control } from "./controls";
import { People } from "./People";
import { PilotConsole } from "./PilotConsole";
import { School, schoolPages, type SchoolPage } from "./School";
import { SignIn } from "./SignIn";
import { useSession } from "./useSession";
import { navigateWorkspace, resolveWorkspace, type Screen, useWorkspacePath, workspacePath } from "./workspaceRoute";

const demoPages: Record<StaffDemoRole, readonly SchoolPage[]> = {
  teacher: ["teacherTools", "attendance", "exams", "questionBank"],
  admin: schoolPages,
  owner: schoolPages,
  super_admin: schoolPages,
  principal: ["students", "admissions", "academicSetup", "attendance", "exams", "teacherTools", "cameraRegistry", "questionBank"],
  coordinator: ["students", "admissions", "academicSetup", "attendance", "exams", "teacherTools", "questionBank"],
  accountant: ["finance", "fees"],
  canteen_vendor: [],
  gate_operator: ["gateDesk", "cameraRegistry"],
  nurse: [],
  receptionist: [],
};

export default function App() {
  const { t, i18n } = useTranslation();
  const language = i18n.resolvedLanguage === "ne" ? "ne" : "en";
  const title = t("product");
  const demoOnly = import.meta.env.VITE_DEV_ROLE_SWITCH === "1";
  const demoEnabled = demoOnly || import.meta.env.VITE_DEMO_ROLE_SWITCHER === "true";
  const connection = useSession(demoEnabled);
  const [queryClient] = useState(() => new QueryClient());
  const path = useWorkspacePath();
  const [demoRedirectFailed, setDemoRedirectFailed] = useState(false);
  const updateSession = connection.update;

  const demoRole = connection.session?.demoRole;
  const pages = demoRole ? demoPages[demoRole] : schoolPages;
  const navigation: readonly Screen[] = !demoRole || demoRole === "super_admin"
    ? ["school", "people", "pilotTools", "canteenPos", "assistant"]
    : demoRole === "admin" || demoRole === "owner"
      ? ["school", "people", "canteenPos", "assistant"]
      : demoRole === "canteen_vendor" ? ["canteenPos"] : pages.length ? ["school", "assistant"] : ["demoProfile"];
  const home = demoRole === "super_admin" ? "pilotTools" : navigation[0];
  const { screen, schoolPage, canonical } = resolveWorkspace(path, navigation, pages, home, demoRole);
  const openScreen = (item: Screen) => navigateWorkspace(
    workspacePath(item, item === "school" ? schoolPage : item === "demoProfile" ? demoRole : undefined),
  );
  const openSchoolPage = (page: SchoolPage) => navigateWorkspace(workspacePath("school", page));

  useEffect(() => {
    if (connection.session && path !== canonical) navigateWorkspace(canonical, true);
  }, [canonical, connection.session, path]);

  const openStaffDemo = useCallback(async (role: StaffDemoRole | "pilot") => {
    const sessionRole = role === "pilot" ? "super_admin" : role;
    const tokens = await api<Tokens>("dev/role-login/", "demo-school", undefined, { role: sessionRole });
    queryClient.clear();
    const landing = demoPages[sessionRole][0];
    const homePath = sessionRole === "super_admin" ? workspacePath("pilotTools")
      : sessionRole === "canteen_vendor" ? workspacePath("canteenPos")
        : landing ? workspacePath("school", landing) : workspacePath("demoProfile", sessionRole);
    navigateWorkspace(homePath, true);
    updateSession({ ...tokens, tenant: "demo-school", demoRole: sessionRole });
  }, [queryClient, updateSession]);

  useEffect(() => {
    if (!demoEnabled || !window.location.hash.startsWith("#demo-")) return;
    const role = demoRoles.find((item) => item === window.location.hash.slice(6));
    if (!role || role === "parent" || role === "student") return;
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    void openStaffDemo(role).catch(() => setDemoRedirectFailed(true));
  }, [demoEnabled, openStaffDemo]);

  useEffect(() => {
    document.documentElement.lang = language;
    document.title = title;
  }, [language, title]);

  return (
    <QueryClientProvider client={queryClient}>
      {demoEnabled && <p className="bg-red-800 px-5 py-2 text-center font-bold text-white">{t("demoBanner")}</p>}
      <div className="min-h-screen bg-muted md:grid md:grid-cols-[16rem_1fr]">
        <aside className="bg-[#0F172A] px-6 py-5 text-slate-50 md:py-9">
          <p className="text-xl font-semibold tracking-tight">{title}</p>
          {connection.session && (
            <nav aria-label={t("workspace")} className="mt-5 flex gap-3 md:flex-col">
              {navigation.map((item) => (
                <button key={item} type="button" className="rounded-md px-3 py-2 text-left text-sm aria-pressed:bg-white/20" aria-pressed={screen === item} onClick={() => openScreen(item)}>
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
              <ThemePicker className={control} labels={{ theme: t("theme"), system: t("themeSystem"), light: t("themeLight"), dark: t("themeDark") }} />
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
                <button type="button" className={control} onClick={() => {
                  queryClient.clear();
                  connection.update(null);
                  navigateWorkspace("/", true);
                }}>{t(demoEnabled ? "demoSwitch" : "signOut")}</button>
              )}
            </div>
          </header>
          <main className="mx-auto max-w-5xl px-5 py-10">
            {connection.session
              ? screen === "people" ? <People request={connection.request} />
                : screen === "pilotTools" ? <PilotConsole request={connection.request} download={connection.download} />
                  : screen === "canteenPos" ? <CanteenPos request={connection.request} />
                  : screen === "demoProfile" ? (
                  <section className="rounded-lg border border-border bg-background p-5">
                    <h1 className="text-xl font-semibold">{t("demoProfile")}</h1>
                    <p>{t("demoTitle")} · {t(`demoRole_${demoRole}`)}</p>
                  </section>
                ) : screen === "assistant" ? (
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
                        if (destination === "pilotTools" && navigation.includes("pilotTools")) openScreen("pilotTools");
                        const page = pages.find((item) => item === destination);
                        if (page) openSchoolPage(page);
                      }}
                    />
                  ) : <School request={connection.request} download={connection.download} page={schoolPage} setPage={openSchoolPage} pages={pages} />
              : <div className="grid gap-5">
                {demoEnabled && (
                  <DemoRolePicker autoEnter={demoOnly} rememberKey={location.origin + ":demo-role"}
                    roles={demoRoles}
                    title={t("demoTitle")} label={t("demoRole")} submitLabel={t("demoEnter")}
                    pendingLabel={t("demoPending")} failureLabel={t("demoFailed")}
                    describe={(role) => t(`demoRole_${role}`)}
                    enter={async (role) => {
                      if (role === "parent" || role === "student") {
                        const portal = new URL(import.meta.env.VITE_DEMO_PORTAL_URL || "/family", location.origin);
                        portal.hash = `demo-${role}`;
                        window.location.assign(portal);
                        return;
                      }
                      await openStaffDemo(role);
                    }}
                  />
                )}
                {demoRedirectFailed && <p role="alert">{t("demoFailed")}</p>}
                {!demoOnly && <a href="/family" className="underline">{t("portal")}</a>}
                {!demoOnly && <SignIn onSignIn={(session) => {
                  queryClient.clear();
                  connection.update(session);
                }} />}
              </div>}
          </main>
        </div>
      </div>
    </QueryClientProvider>
  );
}
