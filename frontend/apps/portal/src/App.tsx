import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AssistantChat, demoRoles, DemoRolePicker, NepaliDigits, ThemePicker, type AssistantAnswer } from "@sansar/ui";
import { useEffect, useState, useSyncExternalStore, type FormEvent } from "react";
import { useTranslation } from "react-i18next";

import { BiometricConsent } from "./BiometricConsent";
import { CreditPaymentReturn } from "./CreditPaymentReturn";
import { BusPanel } from "./BusPanel";
import { ApiError, cachedRead, rpc, type Account, type Tokens } from "./api";
import { NotificationPreferences } from "./NotificationPreferences";
import { HomeworkSubmission, PublishedHomeworkReview } from "./HomeworkSubmission";
import { Login } from "./Login";
import { useSession, type RequestApi } from "./session";
import { WalletPanel } from "./WalletPanel";

type FamilyRole = "parent" | "student";

async function startDemo(role: FamilyRole): Promise<Account> {
  const tenant = "demo-school";
  const tokens = await rpc<Tokens>("dev/role-login/", tenant, undefined, { role });
  return { ...tokens, tenant, namespace: crypto.randomUUID(), demoRole: role };
}

const base = "school/portal/";
const tabs = ["overview", "fees", "wallet", "busTracker", "biometricConsent", "results", "notices", "homework", "leave", "messages", "assistant", "notificationPreferences"] as const;
type Tab = typeof tabs[number];

function familyPath(tab: Tab): string {
  return `/family/${tab.replace(/[A-Z]/g, (letter) => `-${letter.toLowerCase()}`)}`;
}

function subscribeToPath(listener: () => void) {
  window.addEventListener("popstate", listener);
  return () => window.removeEventListener("popstate", listener);
}

function navigateFamily(path: string, replace = false): void {
  if (location.pathname === path) return;
  if (replace) history.replaceState(null, "", path);
  else history.pushState(null, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}
type Student = { id: string; first_name: string; last_name: string };
type Notice = { id: string; title: string; body: string; published_on: string };
type InboxMessage = { id: string; subject: string; body: string; template_code?: string };
type Homework = {
  id: string; title: string; instructions: string; subject: string; due_on: string; file_id: string | null;
  can_submit: boolean; can_submit_file?: boolean; submitted_at: string | null; submitted_late: boolean | null;
  paper_received_on?: string | null; marks?: string | null; max_marks?: string | null; feedback?: string | null;
};
type Summary = {
  balance: number; attendance: Record<string, number>; notices: Notice[];
  exams: { subject__name: string; exam_date: string; starts_at: string }[];
  today?: { attendance: string | null; arrival: string | null; homework_due: number };
};
type Payment = { id: string; receipt_number: string; date: string; amount: number };
type Bill = { id: string; number: string; due: number; due_on: string };
type Result = { id: string; exam_name: string; score: number; grade_points: number; passed: boolean };
type Teacher = { user_id: string; display_name: string };
type Thread = { id: string; student_id: string; subject: string };
type Message = { id: string; body: string; created_at: string };
type PaymentMethod = { id: string; label: string; kind: string };
type Link = { url: string };

function useRead<T>(account: Account, request: RequestApi, path: string, enabled = true) {
  return useQuery({
    queryKey: [account.namespace, path],
    queryFn: () => cachedRead(account.namespace, path, () => request<T>(path)),
    enabled,
    networkMode: "always",
  });
}

export function formatNpr(paisa: number): string {
  const amount = Math.abs(paisa);
  const rupees = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 0 }).format(Math.floor(amount / 100));
  const fraction = String(amount % 100).padStart(2, "0");
  return `Rs. ${paisa < 0 ? "-" : ""}${rupees}.${fraction}`;
}

function Amount({ paisa }: { paisa: number }) {
  const { i18n } = useTranslation();
  const value = formatNpr(paisa);
  return i18n.language === "ne" ? <NepaliDigits value={value} /> : <>{value}</>;
}

function CalendarDate({ value, request }: { value: string; request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const dates = useQuery({
    queryKey: ["calendar", value],
    queryFn: () => request<{ bs: string; preferred_calendar: string }>("utils/date-convert/", { date: value, source: "AD" }),
    enabled: Boolean(value), staleTime: Infinity,
  });
  if (!dates.data) return <time dateTime={value}>{value}</time>;
  const bs = i18n.language === "ne" ? <NepaliDigits value={dates.data.bs} /> : dates.data.bs;
  return <time dateTime={value}>
    {dates.data.preferred_calendar === "BS" ? <>{bs} {t("bs")} · {value} {t("ad")}</> : <>{value} {t("ad")} · {bs} {t("bs")}</>}
  </time>;
}

function Download({ path, request, label, language }: {
  path: string; request: RequestApi; label: string; language?: string;
}) {
  const { t } = useTranslation();
  const [active, setActive] = useState(false);
  const document = useQuery({
    queryKey: ["document", path, language],
    queryFn: async () => (await request<Link | undefined>(path, language ? { language } : {})) ?? null,
    enabled: active,
    refetchInterval: (query) => query.state.data === null && query.state.dataUpdateCount < 12 ? 2500 : false,
  });
  if (document.data?.url) return <a className="button" href={document.data.url}>{label}</a>;
  return <div>
    <button type="button" disabled={active && document.isFetching} onClick={() => {
      if (active) void document.refetch();
      else setActive(true);
    }}>{active && document.data === null ? t("preparing") : label}</button>
    {document.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
  </div>;
}

function Overview({ summary, request, go, messages }: {
  summary: Summary; request: RequestApi; go: (tab: Tab) => void; messages: InboxMessage[];
}) {
  const { t, i18n } = useTranslation();
  const locale = i18n.language === "ne" ? "ne-NP" : "en-NP";
  const arrivalTime = summary.today?.arrival
    ? new Intl.DateTimeFormat(locale, { timeStyle: "short", timeZone: "Asia/Kathmandu" }).format(new Date(summary.today.arrival))
    : null;
  return (
    <div className="cards">
      {summary.today && <section className="panel">
        <h2>{t("todayHeading")}</h2>
        <p>{t("todayAttendance", { status: summary.today.attendance ? t(summary.today.attendance) : t("attendancePending") })}</p>
        {arrivalTime && <p>{t("todayArrival", { time: arrivalTime })}</p>}
        <p>{t("todayHomework", { amount: new Intl.NumberFormat(locale).format(summary.today.homework_due) })}</p>
        <div className="row">
          <button type="button" onClick={() => go("homework")}>{t("homework")}</button>
          <button type="button" onClick={() => go("busTracker")}>{t("busTracker")}</button>
          <button type="button" onClick={() => go("wallet")}>{t("wallet")}</button>
        </div>
      </section>}
      {messages.length > 0 && <section className="panel">
        <h2>{t("schoolUpdates")}</h2>
        <ul>{messages.map((message) => <li key={message.id}>
          {message.template_code === "homework-review-shared"
            ? <a href={`/family/homework/review/${message.id}`} onClick={(event) => {
              if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
              event.preventDefault();
              navigateFamily(event.currentTarget.pathname);
            }}>{message.subject || t("homeworkReview")}</a>
            : message.subject && <strong>{message.subject}</strong>}
          <p>{message.body}</p>
        </li>)}</ul>
      </section>}
      <section className="panel"><h2>{t("feeDue")}</h2><p className="balance"><Amount paisa={summary.balance} /></p>
        <button type="button" className="action" onClick={() => go("fees")}>{t("fees")}</button>
      </section>
      <section className="panel"><h2>{t("monthAttendance")}</h2>
        {["present", "absent", "late", "leave"].map((key) => <p key={key}>{t(key)} · {summary.attendance[key] ?? 0}</p>)}
      </section>
      <section className="panel"><h2>{t("notices")}</h2>
        {summary.notices.length ? <ul>{summary.notices.map((item) => <li key={item.id}>{item.title}</li>)}</ul> : <p>{t("empty")}</p>}
      </section>
      <section className="panel"><h2>{t("upcomingExams")}</h2>
        {summary.exams.length ? <ul>{summary.exams.map((item) => (
          <li key={`${item.subject__name}:${item.exam_date}`}>{item.subject__name} <CalendarDate value={item.exam_date} request={request} /></li>
        ))}</ul> : <p>{t("empty")}</p>}
      </section>
    </div>
  );
}

function Fees({ path, account, request }: { path: string; account: Account; request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const [method, setMethod] = useState("");
  const bills = useRead<Bill[]>(account, request, `${path}bills/`);
  const payments = useRead<Payment[]>(account, request, `${path}payments/`);
  const methods = useRead<{ results: PaymentMethod[] }>(account, request, "school/fees/methods/");
  const pay = useMutation({
    mutationFn: (bill: string) => request<{ reference: string }>(`${path}bills/${bill}/checkout/`, { method_id: method }),
  });
  const providers = methods.data?.data.results.filter((item) => ["esewa", "khalti", "connectips"].includes(item.kind));
  return (
    <>
      <section className="panel"><h2>{t("feeDue")}</h2>
        {providers?.length ? <label>{t("paymentMethod")}<select value={method} onChange={(event) => setMethod(event.target.value)}>
          <option value="">{t("choose")}</option>
          {providers.map((item) => <option key={item.id} value={item.id}>{item.label}</option>)}
        </select></label> : null}
        {bills.data?.data.map((bill) => <article className="row item" key={bill.id}>
          <span>{bill.number} · <Amount paisa={bill.due} /> · <CalendarDate value={bill.due_on} request={request} /></span>
          <button type="button" className="action" disabled={!method || pay.isPending || bills.data?.offline} onClick={() => pay.mutate(bill.id)}>{t("pay")}</button>
        </article>)}
        {bills.data?.data.length === 0 && <p>{t("empty")}</p>}
        {pay.data && <p role="status">{t("checkout")}: {pay.data.reference}</p>}
      </section>
      <section className="panel"><h2>{t("paymentHistory")}</h2>
        {payments.data?.data.map((row) => <article className="row item" key={row.id}>
          <span>{row.receipt_number} · <Amount paisa={row.amount} /></span>
          <Download path={`${path}payments/${row.id}/receipt/`} request={request} language={i18n.language} label={t("receipt")} />
        </article>)}
        {payments.data?.data.length === 0 && <p>{t("empty")}</p>}
      </section>
      {(bills.isError || payments.isError || pay.isError) && <p className="error" role="alert">{t("requestFailed")}</p>}
    </>
  );
}

function Results({ path, account, request }: { path: string; account: Account; request: RequestApi }) {
  const { t } = useTranslation();
  const rows = useRead<Result[]>(account, request, `${path}results/`);
  return (
    <section className="panel"><h2>{t("results")}</h2>
      {rows.data?.data.map((row) => <article className="row item" key={row.id}>
        <div><h3>{row.exam_name}</h3><span>{(row.score / 100).toFixed(2)}% · {t(row.passed ? "passed" : "failed")}</span></div>
        <Download path={`${path}results/${row.id}/pdf/`} request={request} label={t("reportCard")} />
      </article>)}
      {rows.data?.data.length === 0 && <p>{t("empty")}</p>}
      {rows.isError && <p className="error" role="alert">{t("requestFailed")}</p>}
    </section>
  );
}

function Notices({ path, account, request, type }: { path: string; account: Account; request: RequestApi; type: "notices" | "homework" }) {
  const { t } = useTranslation();
  const rows = useRead<(Notice | Homework)[]>(account, request, `${path}${type}/`);
  return <section className="panel"><h2>{t(type)}</h2>
    {rows.data?.data.map((row) => <article key={row.id} className="spaced">
      <h3>{row.title}</h3>
      <CalendarDate request={request} value={"due_on" in row ? row.due_on : row.published_on} />
      <p>{"body" in row ? row.body : row.instructions}</p>
      {"file_id" in row && row.file_id && <Download
        path={`${path}homework/${row.id}/file/`} request={request} label={t("attachment")}
      />}
      {"can_submit" in row && <HomeworkSubmission homework={row} path={path} account={account} request={request} />}
    </article>)}
    {rows.data?.data.length === 0 && <p>{t("empty")}</p>}
    {rows.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
  </section>;
}

function NotifiedHomeworkReview({ id, account, request }: { id: string; account: Account; request: RequestApi }) {
  const { t } = useTranslation();
  const review = useQuery({
    queryKey: [account.namespace, "notified-homework-review", id],
    queryFn: () => request<{
      title: string; first_name: string; last_name: string;
      marks: string; max_marks: string; feedback: string;
    }>(`${base}homework/reviews/notifications/${id}/`),
    retry: false, gcTime: 0, refetchOnMount: "always",
  });
  return <>
    <h1>{t("portal")}</h1>
    <button type="button" onClick={() => navigateFamily(familyPath("overview"))}>{t("overview")}</button>
    <section className="panel">
      <h2>{t("homeworkReview")}</h2>
      {review.isPending && <p role="status">{t("loading")}</p>}
      {review.isError && <p role="alert" className="error">{t(
        review.error instanceof ApiError && [403, 404].includes(review.error.status)
          ? "homeworkReviewUnavailable" : "requestFailed",
      )}</p>}
      {!review.isError && review.data && <>
        <h3>{review.data.title}</h3>
        <p>{review.data.first_name} {review.data.last_name}</p>
        <PublishedHomeworkReview {...review.data} />
      </>}
    </section>
  </>;
}

function Leave({ path, request }: { path: string; request: RequestApi }) {
  const { t } = useTranslation();
  const save = useMutation({ mutationFn: (fields: object) => request(`${path}leave/`, fields) });
  return <section className="panel"><h2>{t("leave")}</h2>
    <form className="narrow" onSubmit={(event: FormEvent<HTMLFormElement>) => {
      event.preventDefault(); save.mutate(Object.fromEntries(new FormData(event.currentTarget)));
    }}>
      <label>{t("startDate")}<input type="date" name="starts_on" required /></label>
      <label>{t("endDate")}<input type="date" name="ends_on" required /></label>
      <label>{t("reason")}<textarea name="reason" required maxLength={300} /></label>
      <button className="action" disabled={save.isPending}>{t("send")}</button>
      {save.isSuccess && <p role="status">{t("submitted")}</p>}
      {save.isError && <p className="error" role="alert">{t("requestFailed")}</p>}
    </form>
  </section>;
}

function Messages({ path, student, account, request }: { path: string; student: string; account: Account; request: RequestApi }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [thread, setThread] = useState("");
  const threadKey = [account.namespace, `${base}threads/`];
  const threads = useQuery({
    queryKey: threadKey, queryFn: () => request<Thread[]>(`${base}threads/`),
  });
  const teachers = useRead<Teacher[]>(account, request, `${path}teachers/`);
  const conversation = `${base}threads/${thread}/messages/`;
  const messages = useQuery({
    queryKey: [account.namespace, conversation], queryFn: () => request<Message[]>(conversation), enabled: Boolean(thread),
  });
  const send = useMutation({
    mutationFn: (data: object) => request<{ id: string }>(thread ? conversation : `${base}threads/`, data),
    onSuccess: (result) => {
      if (!thread) setThread(result.id);
      void client.invalidateQueries({ queryKey: threadKey });
      void client.invalidateQueries({ queryKey: [account.namespace, conversation] });
    },
  });
  return <section className="panel"><h2>{t("messages")}</h2>
    <div className="row">
      <button type="button" onClick={() => setThread("")}>{t("newMessage")}</button>
      {threads.data?.filter((item) => item.student_id === student).map((item) => (
        <button key={item.id} type="button" onClick={() => setThread(item.id)}>{item.subject}</button>
      ))}
    </div>
    {messages.data?.map((item) => <p key={item.id}>{item.body}</p>)}
    <form className="narrow" key={thread || "new"} onSubmit={(event: FormEvent<HTMLFormElement>) => {
      event.preventDefault(); const form = event.currentTarget;
      const values = Object.fromEntries(new FormData(form));
      send.mutate(thread ? values : { ...values, student_id: student }, { onSuccess: () => form.reset() });
    }}>
      {!thread && <>
        <label>{t("teacher")}<select name="teacher_id" required>
          <option value="">{t("choose")}</option>
          {teachers.data?.data.map((item) => <option key={item.user_id} value={item.user_id}>{item.display_name}</option>)}
        </select></label>
        <label>{t("topic")}<input name="topic" required maxLength={150} /></label>
      </>}
      <label>{t("message")}<textarea name="body" required maxLength={5000} /></label>
      <button className="action" disabled={send.isPending}>{t("send")}</button>
    </form>
    {(send.isError || messages.isError || threads.isError) && <p role="alert" className="error">{t("requestFailed")}</p>}
  </section>;
}

function Dashboard({ account, request, integrated }: { account: Account; request: RequestApi; integrated: boolean }) {
  const { t, i18n } = useTranslation();
  const numbers = new Intl.NumberFormat(i18n.language === "ne" ? "ne-NP" : "en-IN");
  const [selected, setSelected] = useState("");
  const [standaloneTab, setStandaloneTab] = useState<Tab>("overview");
  const pathname = useSyncExternalStore(subscribeToPath, () => location.pathname);
  const returningFromPayment = integrated && pathname.startsWith("/family/wallet/payment/");
  const visibleTabs = tabs.filter((item) => account.demoRole !== "student" || item !== "messages");
  const tab = returningFromPayment ? "wallet"
    : integrated ? visibleTabs.find((item) => familyPath(item) === pathname) ?? "overview" : standaloneTab;
  const setTab = (item: Tab) => {
    if (!visibleTabs.includes(item)) return;
    if (integrated) navigateFamily(familyPath(item));
    else setStandaloneTab(item);
  };
  const canonical = familyPath(tab);
  useEffect(() => {
    if (integrated && !returningFromPayment && pathname !== canonical) navigateFamily(canonical, true);
  }, [canonical, integrated, pathname, returningFromPayment]);
  const children = useRead<Student[]>(account, request, `${base}children/`);
  const child = children.data?.data.find((item) => item.id === selected) ?? children.data?.data[0];
  const path = `${base}children/${child?.id ?? ""}/`;
  const summary = useRead<Summary>(account, request, `${path}dashboard/`, Boolean(child) && tab === "overview");
  const inbox = useRead<{ results: InboxMessage[] }>(account, request, "notify/inbox/", tab === "overview");
  const subscribe = useMutation({
    mutationFn: async () => {
      const key = import.meta.env.VITE_WEB_PUSH_KEY as string | undefined;
      if (!key) return;
      const registration = await navigator.serviceWorker.ready;
      const base64 = key.replaceAll("-", "+").replaceAll("_", "/");
      const bytes = Uint8Array.from(atob(base64 + "=".repeat((4 - base64.length % 4) % 4)), (value) => value.charCodeAt(0));
      const subscription = await registration.pushManager.getSubscription()
        ?? await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: bytes });
      const payload = subscription.toJSON();
      await request(`${base}push/`, { endpoint: payload.endpoint, ...payload.keys });
    },
  });
  if (tab === "notificationPreferences") return (
    <>
      <h1>{t("portal")}</h1>
      <button type="button" onClick={() => setTab("overview")}>{t("overview")}</button>
      <NotificationPreferences account={account} request={request} />
    </>
  );
  if (children.isError) return <p role="alert" className="error">{t("requestFailed")}</p>;
  if (!child) return <>
    <p role="status">{t(children.isPending ? "loading" : "empty")}</p>
    <button type="button" onClick={() => setTab("notificationPreferences")}>{t("notificationPreferences")}</button>
  </>;
  return (
    <>
      <h1>{t("portal")}</h1>
      <label>{t("student")}<select value={child.id} onChange={(event) => setSelected(event.target.value)}>
        {children.data?.data.map((item) => <option key={item.id} value={item.id}>{item.first_name} {item.last_name}</option>)}
      </select></label>
      <nav aria-label={t("portal")}>
        {visibleTabs.map((item) => <button key={item} type="button" aria-pressed={tab === item} onClick={() => setTab(item)}>{t(item)}</button>)}
      </nav>
      {(children.data?.offline || summary.data?.offline) && <p role="status" className="notice">{t("offline")}</p>}
      {tab === "overview" && summary.data && <Overview summary={summary.data.data} request={request} go={setTab} messages={inbox.data?.data.results?.slice(0, 5) ?? []} />}
      {tab === "overview" && summary.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
      {tab === "fees" && <Fees key={child.id} path={path} account={account} request={request} />}
      {tab === "results" && <Results path={path} account={account} request={request} />}
      {tab === "biometricConsent" && <BiometricConsent key={child.id} path={path} account={account} request={request} />}
      {tab === "busTracker" && <BusPanel path={path} account={account} request={request} />}
      {tab === "wallet" && <WalletPanel path={path} account={account} request={request} />}
      {(tab === "notices" || tab === "homework") && <Notices path={path} account={account} request={request} type={tab} />}
      {tab === "leave" && <Leave key={child.id} path={path} request={request} />}
      {tab === "messages" && <Messages key={child.id} path={path} student={child.id} account={account} request={request} />}
      {tab === "assistant" && (
        <AssistantChat
          key={child.id}
          labels={{
            title: t("assistant"), intro: t("assistantIntro"), question: t("assistantQuestion"),
            send: t("assistantSend"), thinking: t("assistantThinking"), clear: t("assistantClear"),
            failed: t("requestFailed"), open: t("assistantOpen"),
          }}
          suggestions={["balance", "attendance", "results"].map((topic) => t(`assistantPrompt_${topic}`))}
          ask={(question) => request<AssistantAnswer>("assistant/ask/", { question, surface: "family", student_id: child.id })}
          describe={(answer) => {
            if (answer.balance_paisa !== null) {
              const paisa = BigInt(answer.balance_paisa);
              const absolute = paisa < 0n ? -paisa : paisa;
              const fraction = absolute % 100n;
              const decimals = new Intl.NumberFormat(i18n.language === "ne" ? "ne-NP" : "en-IN", { minimumIntegerDigits: 2 });
              return t("assistantLiveBalance", { amount: `Rs. ${paisa < 0n ? "-" : ""}${numbers.format(absolute / 100n)}.${decimals.format(fraction)}` });
            }
            if (answer.attendance) {
              return t("assistantLiveAttendance", Object.fromEntries(
                ["present", "absent", "late", "leave"].map((status) => [status, numbers.format(answer.attendance?.[status] ?? 0)]),
              ));
            }
            return t(`assistantAnswer_${answer.topic}`, { defaultValue: t("assistantAnswer_unresolved") });
          }}
          open={(destination) => {
            const next = tabs.find((item) => item === destination);
            if (next) setTab(next);
          }}
        />
      )}
      {import.meta.env.VITE_WEB_PUSH_KEY && "serviceWorker" in navigator && "PushManager" in window && (
        <button className="spaced" type="button" disabled={subscribe.isPending || subscribe.isSuccess} onClick={() => subscribe.mutate()}>{t(subscribe.isSuccess ? "notificationsEnabled" : "enableNotifications")}</button>
      )}
      {subscribe.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
    </>
  );
}

export function App({ staffUrl, languageKey = "portal-language" }: { staffUrl?: string; languageKey?: string } = {}) {
  const { t, i18n } = useTranslation();
  const client = useQueryClient();
  const demoOnly = import.meta.env.VITE_DEV_ROLE_SWITCH === "1";
  const demoEnabled = demoOnly || import.meta.env.VITE_DEMO_ROLE_SWITCHER === "true";
  const session = useSession(demoEnabled);
  const integrated = staffUrl !== undefined;
  const pathname = useSyncExternalStore(subscribeToPath, () => location.pathname);
  const reviewId = pathname.match(/^\/family\/homework\/review\/([0-9a-f-]{36})\/?$/i)?.[1];
  const [demoRedirectFailed, setDemoRedirectFailed] = useState(false);
  const update = session.update;
  useEffect(() => {
    if (!demoEnabled) return;
    const role = window.location.hash.slice(6);
    if (!window.location.hash.startsWith("#demo-") || (role !== "parent" && role !== "student")) return;
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
    void startDemo(role).then((account) => { client.clear(); update(account); })
      .catch(() => setDemoRedirectFailed(true));
  }, [client, demoEnabled, update]);
  const language = i18n.resolvedLanguage === "ne" ? "ne" : "en";
  useEffect(() => { document.documentElement.lang = language; document.title = t("portal"); }, [language, t]);
  return (
    <div className="family-workspace">
      {demoEnabled && <p className="demo-mode-banner">{t("demoBanner")}</p>}
      <header><strong>{t("product")}</strong>
        <ThemePicker labels={{ theme: t("theme"), system: t("themeSystem"), light: t("themeLight"), dark: t("themeDark") }} />
        <div className="row">
          <select aria-label={t("language")} value={language} onChange={(event) => {
            localStorage.setItem(languageKey, event.target.value); void i18n.changeLanguage(event.target.value);
          }}><option value="en" lang="en">English</option><option value="ne" lang="ne">नेपाली</option></select>
          {session.account && <button type="button" onClick={() => {
            session.update(null);
            client.clear();
            if (integrated) navigateFamily("/family", true);
          }}>{t(demoEnabled ? "demoSwitch" : "signOut")}</button>}
        </div>
      </header>
      <main>
        {session.account
          ? <>
            <CreditPaymentReturn account={session.account} request={session.request} />
            {reviewId
              ? <NotifiedHomeworkReview key={reviewId} id={reviewId} account={session.account} request={session.request} />
              : <Dashboard key={session.account.namespace} account={session.account} request={session.request} integrated={integrated} />}
          </>
          : <>
            {demoEnabled && (
              <DemoRolePicker autoEnter={demoOnly} rememberKey={location.origin + ":demo-role"}
                roles={demoRoles} title={t("demoTitle")}
                label={t("demoRole")} submitLabel={t("demoEnter")}
                pendingLabel={t("demoPending")} failureLabel={t("demoFailed")}
                describe={(role) => t(`demoRole_${role}`)}
                enter={async (role) => {
                  if (role !== "parent" && role !== "student") {
                    const admin = new URL(staffUrl ?? (import.meta.env.VITE_DEMO_ADMIN_URL || "http://localhost:5173"), location.origin);
                    admin.hash = `demo-${role}`;
                    window.location.assign(admin);
                    return;
                  }
                  const account = await startDemo(role);
                  client.clear();
                  update(account);
                }}
              />
            )}
            {demoRedirectFailed && <p role="alert">{t("demoFailed")}</p>}
            {!demoOnly && staffUrl && <a href={staffUrl}>{t("staffSignIn")}</a>}
            {!demoOnly && <Login onLogin={(account) => { client.clear(); session.update(account); }} />}
          </>}
      </main>
    </div>
  );
}
