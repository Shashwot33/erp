import { useMutation } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import type { RequestApi } from "./useSession";

export function GateDesk({ request }: { request: RequestApi }) {
  const { t } = useTranslation();
  const [card, setCard] = useState("");
  const [direction, setDirection] = useState("in");
  const [key, setKey] = useState(() => crypto.randomUUID());
  const scan = useMutation({
    mutationFn: () => request<{ student_number: string; direction: "in" | "out" }>("school/gate/scans/", {
      card_id: card.trim(), direction, request_id: key,
    }),
    onSuccess: () => { setCard(""); setKey(crypto.randomUUID()); },
  });
  return <section className="grid max-w-lg gap-3 rounded-lg border border-border bg-background p-5">
    <h2 className="text-xl font-semibold">{t("gateDesk")}</h2>
    <form className="grid gap-3" onSubmit={(event) => { event.preventDefault(); if (!scan.isPending) scan.mutate(); }}>
      <label>{t("gateDirection")}<select className={control} value={direction} disabled={scan.isPending}
        onChange={(event) => { setDirection(event.currentTarget.value); setKey(crypto.randomUUID()); scan.reset(); }}>
        <option value="in">{t("gateIn")}</option><option value="out">{t("gateOut")}</option>
      </select></label>
      <label>{t("posCard")}<input className={control} value={card} required autoComplete="off" maxLength={36}
        disabled={scan.isPending} onChange={(event) => { setCard(event.currentTarget.value); setKey(crypto.randomUUID()); scan.reset(); }} /></label>
      <button className={control} disabled={scan.isPending}>{t("gateRecord")}</button>
    </form>
    {scan.data && <p role="status">{t(scan.data.direction === "in" ? "gateIn" : "gateOut")} · {scan.data.student_number}</p>}
    {scan.isError && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
