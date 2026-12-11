import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState, type MouseEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, cachedRead, schoolUpdatesStorageKey, type Account } from "./api";
import type { RequestApi } from "./session";

const inboxPath = "notify/inbox/";
const preferencesPath = `${inboxPath}preferences/`;
const inboxFilters = [
  { value: "all", label: "allSchoolUpdates", empty: "noSchoolUpdates" },
  { value: "unread", label: "notificationUnread", empty: "noUnreadSchoolUpdates" },
  { value: "archived", label: "archivedSchoolUpdates", empty: "noArchivedSchoolUpdates" },
] as const;
type InboxFilter = typeof inboxFilters[number];
type NotificationAction = "archive" | "restore" | "read" | "unread";
const emptyDateRange = { from: "", to: "" };
const quickDateFilters = [
  { value: "today", label: "notificationToday" },
  { value: "last_7_days", label: "notificationLast7Days" },
  { value: "last_30_days", label: "notificationLast30Days" },
] as const;
type QuickDateFilter = typeof quickDateFilters[number]["value"];
type InboxPage = {
  next: string | null;
  previous: string | null;
  results: { id: string; subject: string; body: string; template_code?: string; read_at?: string | null }[];
};

function readLocalFilters(key: string) {
  try {
    return sessionStorage.getItem(key) ?? "";
  } catch {
    return "";
  }
}

function readSavedFilters(query: string) {
  const params = new URLSearchParams(query);
  const filter = inboxFilters.find((option) => option.value === params.get("filter")) ?? inboxFilters[0];
  const quickDate = quickDateFilters.find((option) => option.value === params.get("period"))?.value ?? null;
  const sort = params.get("sort");
  const type = params.get("type");
  const from = params.get("from_date") ?? "";
  const to = params.get("to_date") ?? "";
  const validDate = (value: string) => {
    const time = Date.parse(value);
    return !value || (Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value);
  };
  const dateRange = !quickDate && validDate(from) && validDate(to) && (!from || !to || from <= to)
    ? { from, to } : emptyDateRange;
  return { filter, quickDate, sort, type, dateRange, search: (params.get("search") ?? "").slice(0, 200) };
}

export function useSetNotificationRead(account: Account, request: RequestApi) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => request(`${inboxPath}${id}/read/`, {}),
    onSuccess: () => client.invalidateQueries({ queryKey: [account.namespace, "inbox"] }),
  });
}

function useUnreadNotifications(account: Account, request: RequestApi) {
  return useQuery({
    queryKey: [account.namespace, "inbox", "unread-count"],
    queryFn: () => request<{ unread_count: number }>(`${inboxPath}unread-count/`),
    refetchInterval: 60_000,
  });
}

export function UnreadNotifications({ account, request }: { account: Account; request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const unread = useUnreadNotifications(account, request);
  if (typeof unread.data?.unread_count !== "number") return null;
  const number = new Intl.NumberFormat(i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN");
  return <span aria-live="polite" className="tabular-nums">
    {t("unreadNotifications", { count: unread.data.unread_count, amount: number.format(unread.data.unread_count) })}
  </span>;
}

type SchoolUpdatesProps = {
  account: Account; request: RequestApi; openReview: (event: MouseEvent<HTMLAnchorElement>) => void;
};
type SavedInboxFilters = { query: string | null };

export function SchoolUpdates(props: SchoolUpdatesProps) {
  const { t } = useTranslation();
  const preferences = useQuery({
    queryKey: [props.account.namespace, preferencesPath],
    queryFn: () => props.request<SavedInboxFilters>(preferencesPath),
    retry: false,
    staleTime: Infinity,
    networkMode: "always",
  });
  if (preferences.isPending) return <p role="status">{t("loading")}</p>;
  return <SchoolUpdatesList {...props} serverQuery={preferences.data?.query} />;
}

function SchoolUpdatesList({ account, request, openReview, serverQuery }: SchoolUpdatesProps & {
  serverQuery: string | null | undefined;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const storageKey = schoolUpdatesStorageKey(account.namespace);
  const [initialQuery] = useState(() => serverQuery ?? readLocalFilters(storageKey));
  const [saved] = useState(() => readSavedFilters(initialQuery));
  const lastRequested = useRef(serverQuery === undefined ? initialQuery : serverQuery ?? "");
  const preferences = useMutation({
    mutationFn: (query: string) => request<SavedInboxFilters>(preferencesPath, { query }),
    scope: { id: storageKey },
    onSuccess: (result) => client.setQueryData([account.namespace, preferencesPath], result),
  });
  const savePreferences = preferences.mutate;
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<InboxFilter>(saved.filter);
  const [sort, setSort] = useState<"newest" | "oldest">(saved.sort === "oldest" ? "oldest" : "newest");
  const [notificationType, setNotificationType] = useState<string>(
    saved.type === "homework" || saved.type === "general" ? saved.type : "all",
  );
  const [searchInput, setSearchInput] = useState(saved.search);
  const [search, setSearch] = useState(saved.search);
  const [dateInput, setDateInput] = useState(saved.dateRange);
  const [dateRange, setDateRange] = useState(saved.dateRange);
  const [quickDate, setQuickDate] = useState<QuickDateFilter | null>(saved.quickDate);
  const [dateError, setDateError] = useState(false);
  const [selection, setSelection] = useState<Set<string>>(() => new Set());
  const [undoToken, setUndoToken] = useState<string | null>(null);
  const archived = filter.value === "archived";
  const params = new URLSearchParams();
  if (filter.value !== "all") params.set("filter", filter.value);
  if (sort === "oldest") params.set("sort", sort);
  if (notificationType !== "all") params.set("type", notificationType);
  if (search) params.set("search", search);
  if (dateRange.from) params.set("from_date", dateRange.from);
  if (dateRange.to) params.set("to_date", dateRange.to);
  if (quickDate) params.set("period", quickDate);
  const appliedFilters = params.toString();
  useEffect(() => {
    try {
      if (appliedFilters) sessionStorage.setItem(storageKey, appliedFilters);
      else sessionStorage.removeItem(storageKey);
    } catch {
      // Filters still work if session storage is unavailable.
    }
  }, [appliedFilters, storageKey]);
  useEffect(() => {
    if (lastRequested.current !== appliedFilters) {
      lastRequested.current = appliedFilters;
      savePreferences(appliedFilters);
    }
  }, [appliedFilters, savePreferences]);
  if (page > 1) params.set("page", String(page));
  const path = params.size ? `${inboxPath}?${params}` : inboxPath;
  const inbox = useQuery({
    queryKey: [account.namespace, "inbox", path],
    queryFn: () => cachedRead(account.namespace, path, () => request<InboxPage>(path)),
    networkMode: "always",
    retry: (failures, error) => failures < 3 && !(error instanceof ApiError && error.status === 404),
  });
  const unread = useUnreadNotifications(account, request);
  const markAllRead = useMutation({
    mutationFn: () => request<{ undo_token: string | null }>(`${inboxPath}read-all/`, { with_undo: true }),
    onSuccess: (result) => {
      if (filter.value === "unread") setPage(1);
      setSelection(new Set());
      setUndoToken(result.undo_token);
      undo.reset();
      return client.invalidateQueries({ queryKey: [account.namespace, "inbox"] });
    },
  });
  const changeNotifications = useMutation({
    mutationFn: ({ ids, action }: { ids: string[]; action: NotificationAction }) =>
      request<{ undo_token: string | null } | undefined>(`${inboxPath}bulk-${action}/`, {
        message_ids: ids,
        with_undo: true,
      }),
    onSuccess: (result, { action }) => {
      if (filter.value === "unread" || action === "archive" || action === "restore") setPage(1);
      setSelection(new Set());
      setUndoToken(result?.undo_token ?? null);
      undo.reset();
      return client.invalidateQueries({ queryKey: [account.namespace, "inbox"] });
    },
  });
  const undo = useMutation({
    mutationFn: (token: string) => request<void>(`${inboxPath}bulk-undo/`, { undo_token: token }),
    onSuccess: () => {
      setUndoToken(null);
      setPage(1);
      setSelection(new Set());
      return client.invalidateQueries({ queryKey: [account.namespace, "inbox"] });
    },
    onError: (error) => {
      if (error instanceof ApiError && [400, 404, 409].includes(error.status)) setUndoToken(null);
    },
  });
  const saving = markAllRead.isPending || changeNotifications.isPending || undo.isPending;
  const updates = inbox.data?.data;
  const messages = updates?.results ?? [];
  const selected = messages.filter((message) => selection.has(message.id));
  const selectedIds = selected.map((message) => message.id);
  const allSelected = messages.length > 0 && selectedIds.length === messages.length;
  const archiveAction = archived ? "restore" : "archive";
  const goToPage = (next: number) => {
    setPage(next);
    setSelection(new Set());
  };
  const clearSearchAndDates = () => {
    setSearchInput("");
    setSearch("");
    setDateInput(emptyDateRange);
    setDateRange(emptyDateRange);
    setQuickDate(null);
    setDateError(false);
    goToPage(1);
  };
  const clearAllFilters = () => {
    clearSearchAndDates();
    setNotificationType("all");
    setFilter(inboxFilters[0]);
    setSort("newest");
  };
  return <section className="panel">
    <div className="row">
      <h2>{t("schoolUpdates")}</h2>
      {!archived && <button type="button" disabled={saving || !unread.data?.unread_count || inbox.data?.offline}
        onClick={() => markAllRead.mutate()}>{t("markAllNotificationsRead")}</button>}
    </div>
    {undoToken && <div className="row">
      <span role="status">{t("notificationUpdated")}</span>
      <button type="button" disabled={saving || inbox.data?.offline} onClick={() => undo.mutate(undoToken)}>
        {t("undoNotificationChange")}
      </button>
    </div>}
    {undo.isError && <p role="alert" className="error">{t("notificationUndoFailed")}</p>}
    {preferences.isPending && <p role="status">{t("savingNotificationFilters")}</p>}
    {preferences.isError && <div role="alert" className="error">
      <p>{t("notificationFiltersSaveFailed")}</p>
      <button type="button" onClick={() => savePreferences(appliedFilters)}>{t("retryNotificationFilters")}</button>
    </div>}
    <form className="row" role="search" aria-label={t("searchSchoolUpdates")} onSubmit={(event) => {
      event.preventDefault();
      if (dateInput.from && dateInput.to && dateInput.from > dateInput.to) {
        setDateError(true);
        return;
      }
      setDateError(false);
      setSearch(searchInput.trim());
      setDateRange(dateInput);
      if (dateInput.from || dateInput.to) setQuickDate(null);
      goToPage(1);
    }}>
      <label>{t("searchSchoolUpdates")}
        <input type="search" maxLength={200} value={searchInput}
          onChange={(event) => setSearchInput(event.target.value)} />
      </label>
      <label>{t("notificationFromDate")}
        <input type="date" value={dateInput.from} onChange={(event) => {
          setDateError(false);
          setDateInput({ ...dateInput, from: event.target.value });
        }} />
      </label>
      <label>{t("notificationToDate")}
        <input type="date" value={dateInput.to} onChange={(event) => {
          setDateError(false);
          setDateInput({ ...dateInput, to: event.target.value });
        }} />
      </label>
      <button type="submit">{t("searchNotifications")}</button>
      {(searchInput || search || quickDate || dateInput.from || dateInput.to || dateRange.from || dateRange.to) && <button type="button"
        onClick={clearSearchAndDates}>{t(quickDate || dateInput.from || dateInput.to || dateRange.from || dateRange.to ? "clearNotificationFilters" : "clearNotificationSearch")}</button>}
      {dateError && <p role="alert" className="error">{t("invalidNotificationDateRange")}</p>}
    </form>
    <div className="row" role="group" aria-label={t("notificationQuickDates")}>
      {quickDateFilters.map((option) => <button key={option.value} type="button"
        aria-pressed={quickDate === option.value} onClick={() => {
          setQuickDate(quickDate === option.value ? null : option.value);
          setDateInput(emptyDateRange);
          setDateRange(emptyDateRange);
          setDateError(false);
          setSearch(searchInput.trim());
          goToPage(1);
        }}>{t(option.label)}</button>)}
    </div>
    <div className="row" role="group" aria-label={t("filterSchoolUpdates")}>
      {inboxFilters.map((option) => <button key={option.value} type="button"
        aria-pressed={filter.value === option.value} onClick={() => {
          setFilter(option);
          goToPage(1);
        }}>{t(option.label)}</button>)}
    </div>
    <div className="row">
      <label>{t("sortSchoolUpdates")}
        <select value={sort} onChange={(event) => {
          setSort(event.target.value === "oldest" ? "oldest" : "newest");
          goToPage(1);
        }}>
          <option value="newest">{t("notificationNewestFirst")}</option>
          <option value="oldest">{t("notificationOldestFirst")}</option>
        </select>
      </label>
      <label>{t("filterNotificationType")}
        <select value={notificationType} onChange={(event) => {
          setNotificationType(event.target.value);
          goToPage(1);
        }}>
          <option value="all">{t("notificationAllTypes")}</option>
          <option value="homework">{t("homework")}</option>
          <option value="general">{t("notificationGeneralType")}</option>
        </select>
      </label>
      <button type="button" onClick={clearAllFilters}>{t("clearAllNotificationFilters")}</button>
    </div>
    {!!messages.length && <div className="row">
      <label className="row">
        <input type="checkbox" checked={allSelected} disabled={saving || inbox.data?.offline}
          ref={(input) => {
            if (input) input.indeterminate = selectedIds.length > 0 && !allSelected;
          }}
          onChange={(event) => setSelection(new Set(
            event.currentTarget.checked ? messages.map((message) => message.id) : [],
          ))} />
        {t("selectAllNotifications")}
      </label>
      <button type="button" disabled={saving || !selectedIds.length || inbox.data?.offline}
        onClick={() => changeNotifications.mutate({ ids: selectedIds, action: archiveAction })}>
        {t(archived ? "restoreSelectedNotifications" : "archiveSelectedNotifications")}
      </button>
      {!archived && <>
        <button type="button" disabled={saving || inbox.data?.offline || !selected.some((message) => message.read_at === null)}
          onClick={() => changeNotifications.mutate({ ids: selectedIds, action: "read" })}>
          {t("markSelectedNotificationsRead")}
        </button>
        <button type="button" disabled={saving || inbox.data?.offline || !selected.some((message) => message.read_at != null)}
          onClick={() => changeNotifications.mutate({ ids: selectedIds, action: "unread" })}>
          {t("markSelectedNotificationsUnread")}
        </button>
      </>}
    </div>}
    {inbox.isPending && <p role="status">{t("loading")}</p>}
    {inbox.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
    {updates && !messages.length && <p>{t(search || quickDate || dateRange.from || dateRange.to || notificationType !== "all" ? "noMatchingNotifications" : filter.empty)}</p>}
    {markAllRead.isError && <p role="alert" className="error">{t("notificationReadAllFailed")}</p>}
    {changeNotifications.isError && <p role="alert" className="error">{t(
      changeNotifications.variables?.action === "restore" ? "notificationRestoreFailed"
        : changeNotifications.variables?.action === "archive" ? "notificationArchiveFailed" : "notificationReadChangeFailed",
    )}</p>}
    <ul>{messages.map((message) => <li key={message.id}>
      <input type="checkbox" checked={selection.has(message.id)} disabled={saving || inbox.data?.offline}
        aria-label={t("selectNotification", { subject: message.subject || t("schoolUpdates") })}
        onChange={(event) => {
          const checked = event.currentTarget.checked;
          setSelection((current) => {
            const next = new Set(current);
            if (checked) next.add(message.id);
            else next.delete(message.id);
            return next;
          });
        }} />
      {message.template_code === "homework-review-shared"
        ? <a href={`/family/homework/review/${message.id}`} onClick={openReview}>
          {message.subject || t("homeworkReview")}
        </a>
        : message.subject && <strong>{message.subject}</strong>}
      {message.read_at === null && <> · <span>{t("notificationUnread")}</span></>}
      <p>{message.body}</p>
      {!archived && message.read_at != null &&
        <button type="button" disabled={saving || inbox.data?.offline}
          onClick={() => changeNotifications.mutate({ ids: [message.id], action: "unread" })}>
          {t("markNotificationUnread")}
        </button>}
      {!archived && message.read_at === null &&
        <button type="button" disabled={saving || inbox.data?.offline}
          onClick={() => changeNotifications.mutate({ ids: [message.id], action: "read" })}>
          {t("markNotificationRead")}
        </button>}
      <button type="button" disabled={saving || inbox.data?.offline}
        onClick={() => changeNotifications.mutate({ ids: [message.id], action: archiveAction })}>
        {t(archived ? "restoreNotification" : "archiveNotification")}
      </button>
    </li>)}</ul>
    {(page > 1 || updates?.next) && <div className="row">
      <button type="button" disabled={page === 1} onClick={() => goToPage(page - 1)}>{t("previousUpdates")}</button>
      <button type="button" disabled={!updates?.next} onClick={() => goToPage(page + 1)}>{t("nextUpdates")}</button>
    </div>}
  </section>;
}
