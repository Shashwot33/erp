import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { action, control } from "./controls";
import type { RequestApi } from "./useSession";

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
  const [domain, setDomain] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [secret, setSecret] = useState("");
  const key = ["school-identity"];
  const config = useQuery({ queryKey: [...key, "domain"], queryFn: () => request<{ domain: string }>("identity/domain/") });
  const queue = useQuery({
    queryKey: [...key, "queue", page],
    queryFn: () => request<{ results: Mailbox[]; next: string | null; previous: string | null }>(`identity/queue/?page=${page}`),
    refetchInterval: 15000,
  });
  const reload = () => { void client.invalidateQueries({ queryKey: key }); };
  const save = useMutation({
    mutationFn: () => request<{ domain: string }>("identity/domain/", { domain }, "PUT"),
    onSuccess: ({ domain: saved }) => { setDomain(saved); reload(); },
  });
  const bulk = useMutation({
    mutationFn: () => request<{ queued: number }>("identity/queue/", {}),
    onSuccess: reload,
  });
  const retry = useMutation({
    mutationFn: (id: string) => request(`identity/queue/${id}/retry/`, {}),
    onSuccess: reload,
  });
  const claim = useMutation({
    mutationFn: (id: string) => request<{ password: string }>(`identity/queue/${id}/claim/`, {}),
    onSuccess: ({ password }) => { setSecret(password); claim.reset(); reload(); },
  });

  return (
    <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
      <h2 className="text-xl font-semibold">{t("schoolIdentity")}</h2>
      <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => { event.preventDefault(); save.mutate(); }}>
        <label className="grid gap-2">{t("schoolEmailDomain")}
          <input className={control} value={domain ?? config.data?.domain ?? ""} onChange={(event) => setDomain(event.target.value)} required />
        </label>
        <button className={action} disabled={save.isPending || domain === null}>{t("save")}</button>
      </form>
      <div>
        <button type="button" className={control} disabled={!config.data?.domain || bulk.isPending} onClick={() => bulk.mutate()}>
          {t("schoolMailboxQueue")}
        </button>
        {bulk.data && <p role="status">{t("schoolMailboxQueued", { count: bulk.data.queued })}</p>}
      </div>
      {secret && (
        <div role="status" className="grid gap-2 rounded border border-border p-3">
          <label>{t("schoolMailboxInitialPassword")}<input className={control} value={secret} readOnly /></label>
          <button className={control} type="button" onClick={() => setSecret("")}>{t("back")}</button>
        </div>
      )}
      {(config.isError || queue.isError || save.isError || bulk.isError || retry.isError || claim.isError)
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
            {row.status === "created" && row.credential_expires_at && (
              <button type="button" className={control} disabled={Boolean(secret) || claim.isPending} onClick={() => claim.mutate(row.id)}>{t("schoolMailboxClaim")}</button>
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

