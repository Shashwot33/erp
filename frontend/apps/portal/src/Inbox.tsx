import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type MouseEvent } from "react";
import { useTranslation } from "react-i18next";

import { ApiError, cachedRead, type Account } from "./api";
import type { RequestApi } from "./session";

const inboxPath = "notify/inbox/";
const inboxFilters = [
  { value: "all", label: "allSchoolUpdates", empty: "noSchoolUpdates" },
  { value: "unread", label: "notificationUnread", empty: "noUnreadSchoolUpdates" },
  { value: "archived", label: "archivedSchoolUpdates", empty: "noArchivedSchoolUpdates" },
] as const;
type InboxFilter = typeof inboxFilters[number];
type InboxPage = {
  next: string | null;
  previous: string | null;
  results: { id: string; subject: string; body: string; template_code?: string; read_at?: string | null }[];
};

export function useSetNotificationRead(account: Account, request: RequestApi, read = true) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => request(`${inboxPath}${id}/${read ? "read" : "unread"}/`, {}),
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

export function SchoolUpdates({ account, request, openReview }: {
  account: Account; request: RequestApi; openReview: (event: MouseEvent<HTMLAnchorElement>) => void;
}) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [page, setPage] = useState(1);
  const [filter, setFilter] = useState<InboxFilter>(inboxFilters[0]);
  const archived = filter.value === "archived";
  const params = new URLSearchParams();
  if (filter.value !== "all") params.set("filter", filter.value);
  if (page > 1) params.set("page", String(page));
  const path = params.size ? `${inboxPath}?${params}` : inboxPath;
  const inbox = useQuery({
    queryKey: [account.namespace, "inbox", filter.value, page],
    queryFn: () => cachedRead(account.namespace, path, () => request<InboxPage>(path)),
    networkMode: "always",
    retry: (failures, error) => failures < 3 && !(error instanceof ApiError && error.status === 404),
  });
  const markRead = useSetNotificationRead(account, request);
  const markUnread = useSetNotificationRead(account, request, false);
  const unread = useUnreadNotifications(account, request);
  const markAllRead = useMutation({
    mutationFn: () => request<void>(`${inboxPath}read-all/`, {}),
    onSuccess: () => client.invalidateQueries({ queryKey: [account.namespace, "inbox"] }),
  });
  const changeArchive = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "archive" | "restore" }) =>
      request<void>(`${inboxPath}${id}/${action}/`, {}),
    onSuccess: () => {
      setPage(1);
      return client.invalidateQueries({ queryKey: [account.namespace, "inbox"] });
    },
  });
  const saving = markRead.isPending || markUnread.isPending || markAllRead.isPending || changeArchive.isPending;
  const updates = inbox.data?.data;
  const messages = updates?.results ?? [];
  const resetUnreadPage = () => {
    if (filter.value === "unread") setPage(1);
  };
  return <section className="panel">
    <div className="row">
      <h2>{t("schoolUpdates")}</h2>
      {!archived && <button type="button" disabled={saving || !unread.data?.unread_count || inbox.data?.offline}
        onClick={() => markAllRead.mutate(undefined, { onSuccess: resetUnreadPage })}>{t("markAllNotificationsRead")}</button>}
    </div>
    <div className="row" role="group" aria-label={t("filterSchoolUpdates")}>
      {inboxFilters.map((option) => <button key={option.value} type="button"
        aria-pressed={filter.value === option.value} onClick={() => {
          setFilter(option);
          setPage(1);
        }}>{t(option.label)}</button>)}
    </div>
    {inbox.isPending && <p role="status">{t("loading")}</p>}
    {inbox.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
    {updates && !messages.length && <p>{t(filter.empty)}</p>}
    {markRead.isError && <p role="alert" className="error">{t("requestFailed")}</p>}
    {markUnread.isError && <p role="alert" className="error">{t("notificationMarkUnreadFailed")}</p>}
    {markAllRead.isError && <p role="alert" className="error">{t("notificationReadAllFailed")}</p>}
    {changeArchive.isError && <p role="alert" className="error">{t(
      changeArchive.variables?.action === "restore" ? "notificationRestoreFailed" : "notificationArchiveFailed",
    )}</p>}
    <ul>{messages.map((message) => <li key={message.id}>
      {message.template_code === "homework-review-shared"
        ? <a href={`/family/homework/review/${message.id}`} onClick={openReview}>
          {message.subject || t("homeworkReview")}
        </a>
        : message.subject && <strong>{message.subject}</strong>}
      {message.read_at === null && <> · <span>{t("notificationUnread")}</span></>}
      <p>{message.body}</p>
      {!archived && message.read_at != null &&
        <button type="button" disabled={saving || inbox.data?.offline} onClick={() => markUnread.mutate(message.id)}>
          {t("markNotificationUnread")}
        </button>}
      {!archived && message.read_at === null && message.template_code !== "homework-review-shared" &&
        <button type="button" disabled={saving}
          onClick={() => markRead.mutate(message.id, { onSuccess: resetUnreadPage })}>
          {t("markNotificationRead")}
        </button>}
      <button type="button" disabled={saving || inbox.data?.offline}
        onClick={() => changeArchive.mutate({ id: message.id, action: archived ? "restore" : "archive" })}>
        {t(archived ? "restoreNotification" : "archiveNotification")}
      </button>
    </li>)}</ul>
    {(page > 1 || updates?.next) && <div className="row">
      <button type="button" disabled={page === 1} onClick={() => setPage(page - 1)}>{t("previousUpdates")}</button>
      <button type="button" disabled={!updates?.next} onClick={() => setPage(page + 1)}>{t("nextUpdates")}</button>
    </div>}
  </section>;
}
