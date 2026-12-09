import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

type Policy = {
  domain: string;
  student_alias: string;
  staff_alias: string;
  transliterate: boolean;
  suspension_grace_days: number;
};

type Mailbox = {
  id: string;
  address: string;
  status: "pending" | "created" | "failed" | "suspended";
  failure_code: string;
  credential_expires_at: string | null;
};

export function SchoolIdentity({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const client = useQueryClient();
  const [draft, setDraft] = useState<Partial<Policy>>({});
  const [page, setPage] = useState(1);
  const [secret, setSecret] = useState<{ address: string; password: string } | null>(null);
  const key = ["school-identity"];
  const config = useQuery({ queryKey: [...key, "domain"], queryFn: () => request<Policy>("identity/domain/") });
  const queue = useQuery({
    queryKey: [...key, "queue", page],
    queryFn: () => request<{ results: Mailbox[]; next: string | null; previous: string | null }>(`identity/queue/?page=${page}`),
    refetchInterval: 15000,
  });
  const reload = () => { void client.invalidateQueries({ queryKey: key }); };
  const save = useMutation({
    mutationFn: () => request<Policy>("identity/domain/", { ...config.data, ...draft }, "PUT"),
    onSuccess: () => { setDraft({}); reload(); },
  });
  const bulk = useMutation({
    mutationFn: () => request<{ queued: number }>("identity/queue/", {}),
    onSuccess: reload,
  });
  const retry = useMutation({
    mutationFn: (id: string) => request(`identity/queue/${id}/retry/`, {}),
    onSuccess: reload,
  });
  const changeAccount = useMutation({
    mutationFn: ({ id, action }: { id: string; action: "reset" | "restore" }) =>
      request(`identity/queue/${id}/action/`, { action }),
    onSuccess: reload,
  });
  const claim = useMutation({
    mutationFn: ({ id }: Mailbox) => request<{ password: string }>(`identity/queue/${id}/claim/`, {}),
    onSuccess: ({ password }, row) => { setSecret({ password, address: row.address }); claim.reset(); reload(); },
  });

  return (
    <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("schoolIdentity")}</h2>
      <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
        <label className="grid gap-2">{t("schoolEmailDomain")}
          <input className={control} value={draft.domain ?? config.data?.domain ?? ""} onChange={(event) => setDraft({ ...draft, domain: event.target.value })} required />
        </label>
        <label className="grid gap-2">{t("studentAliasPattern")}
          <input className={control} value={draft.student_alias ?? config.data?.student_alias ?? ""} onChange={(event) => setDraft({ ...draft, student_alias: event.target.value })} required />
        </label>
        <label className="grid gap-2">{t("staffAliasPattern")}
          <input className={control} value={draft.staff_alias ?? config.data?.staff_alias ?? ""} onChange={(event) => setDraft({ ...draft, staff_alias: event.target.value })} required />
        </label>
        <label><input type="checkbox" checked={draft.transliterate ?? config.data?.transliterate ?? true} onChange={(event) => setDraft({ ...draft, transliterate: event.target.checked })} /> {t("transliterateNames")}</label>
        <label className="grid gap-2">{t("mailboxGrace")}
          <input className={control} type="number" min={0} max={365} value={draft.suspension_grace_days ?? config.data?.suspension_grace_days ?? 0} onChange={(event) => setDraft({ ...draft, suspension_grace_days: Number(event.target.value) })} />
        </label>
        <button className={action} disabled={save.isPending || !Object.keys(draft).length}>{t("save")}</button>
      </form>
      <div>
        <button type="button" className={control} disabled={!config.data?.domain || bulk.isPending} onClick={() => bulk.mutate()}>
          {t("schoolMailboxQueue")}
        </button>
        {bulk.data && <p role="status">{t("schoolMailboxQueued", { count: bulk.data.queued })}</p>}
      </div>
      {secret && (
        <div role="status" className="school-mailbox-slip grid gap-2 rounded border border-border p-3">
          <p>{secret.address}</p>
          <label>{t("schoolMailboxInitialPassword")}<output className={control}>{secret.password}</output></label>
          <button className={control} type="button" onClick={() => window.print()}>{t("printCredentialSlip")}</button>
          <button className={control} type="button" onClick={() => setSecret(null)}>{t("back")}</button>
        </div>
      )}
      {(config.isError || queue.isError || save.isError || bulk.isError || retry.isError || changeAccount.isError || claim.isError)
        && <p role="alert">{t("requestFailed")}</p>}
      <ul className="grid gap-2">
        {queue.data?.results.map((row) => (
          <li key={row.id} className="flex flex-wrap items-center justify-between gap-2 border-b border-border py-2">
            <div>
              <p className="break-all">{row.address}</p>
              <p>{t(`schoolMailboxStatus_${row.status}`)}</p>
              {row.failure_code === "google_workspace_unconfigured" && <p>{t("schoolMailboxUnconfigured")}</p>}
            </div>
            {row.status === "failed" && <button type="button" className={control} disabled={retry.isPending} onClick={() => retry.mutate(row.id)}>{t("schoolMailboxRetry")}</button>}
            {(row.status === "created" || row.status === "suspended") && (
              <button type="button" className={control} disabled={changeAccount.isPending} onClick={() => changeAccount.mutate({ id: row.id, action: row.status === "created" ? "reset" : "restore" })}>
                {t(row.status === "created" ? "mailboxReset" : "mailboxRestore")}
              </button>
            )}
            {row.status === "created" && row.credential_expires_at && (
              <button type="button" className={control} disabled={Boolean(secret) || claim.isPending} onClick={() => claim.mutate(row)}>{t("schoolMailboxClaim")}</button>
            )}
          </li>
        ))}
      </ul>
      <div className="flex gap-2">
        {queue.data?.previous && <button type="button" className={control} onClick={() => setPage(page - 1)}>{t("back")}</button>}
        {queue.data?.next && <button type="button" className={control} onClick={() => setPage(page + 1)}>{t("next")}</button>}
      </div>
    </section>
  );
}

