import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

type Camera = { id: string; name: string; code: string; location: string };
type Registry = { enabled: boolean; can_manage: boolean; cameras: Camera[] };

export function CameraRegistry({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const query = useQueryClient();
  const [pending, setPending] = useState(false);
  const [failed, setFailed] = useState(false);
  const registry = useQuery({
    queryKey: ["camera-registry"],
    queryFn: () => request<Registry>("school/cctv/cameras/"),
    retry: false,
  });
  return <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
    <h2 className="text-xl font-semibold">{t("cameraRegistry")}</h2>
    {registry.isPending && <p role="status">{t("loading")}</p>}
    {registry.data && !registry.data.enabled && <p>{t("cameraDisabled")}</p>}
    {registry.data?.enabled && registry.data.cameras.length === 0 && <p>{t("emptyRecords")}</p>}
    <ul className="divide-y divide-border">{registry.data?.cameras.map((camera) => (
      <li key={camera.id} className="grid gap-1 py-2">
        <strong>{camera.name}</strong>
        <span>{camera.location} · {camera.code}</span>
      </li>
    ))}</ul>
    {registry.data?.can_manage && <form className="grid max-w-lg gap-2" onSubmit={async (event) => {
      event.preventDefault();
      if (pending) return;
      const form = event.currentTarget;
      const values = Object.fromEntries(new FormData(form));
      form.reset();
      setPending(true);
      setFailed(false);
      try {
        await request("school/cctv/cameras/register/", values);
        await query.invalidateQueries({ queryKey: ["camera-registry"] });
      } catch {
        setFailed(true);
      } finally {
        setPending(false);
      }
    }}>
      <label>{t("cameraCode")}<input className={control} name="code" maxLength={50} required /></label>
      <label>{t("cameraName")}<input className={control} name="name" maxLength={120} required /></label>
      <label>{t("cameraLocation")}<input className={control} name="location" maxLength={120} required /></label>
      <label>{t("cameraConnection")}<input className={control} name="stream_url" type="password" autoComplete="off" maxLength={2048} required /></label>
      <button className={control} disabled={pending}>{t("cameraRegister")}</button>
    </form>}
    {(failed || registry.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
