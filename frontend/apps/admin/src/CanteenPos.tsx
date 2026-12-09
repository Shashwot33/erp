import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import { formatNpr } from "./formatNpr";
import type { RequestApi } from "./useSession";

type Shop = { id: string; name: string };
type Product = { id: string; name: string; barcode: string; category: string; price_paisa: string; stock: number };

export function CanteenPos({ request }: { request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const [shop, setShop] = useState("");
  const [barcode, setBarcode] = useState("");
  const root = "school/pos/shops/";
  const shops = useQuery({ queryKey: ["pos-shops"], queryFn: () => request<Shop[]>(root), retry: false });
  const activeShop = shop || shops.data?.[0]?.id || "";
  const products = useQuery({
    queryKey: ["pos-products", activeShop, barcode],
    queryFn: () => request<Product[]>(`${root}${activeShop}/products/${barcode ? `?barcode=${encodeURIComponent(barcode)}` : ""}`),
    enabled: Boolean(activeShop),
    retry: false,
  });
  const locale = i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN";
  return <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
    <h1 className="text-xl font-semibold">{t("canteenPos")}</h1>
    {shops.data?.length === 0 && <p>{t("posNoShops")}</p>}
    {!!shops.data?.length && <>
      <label className="grid gap-2">{t("posShop")}
        <select className={control} value={activeShop} onChange={(event) => {
          setShop(event.currentTarget.value);
          setBarcode("");
        }}>
          {shops.data.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}
        </select>
      </label>
      <form className="flex flex-wrap items-end gap-2" onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        setBarcode(String(new FormData(form).get("barcode")).trim());
        form.reset();
      }}>
        <label className="grid gap-2">{t("posBarcode")}<input className={control} name="barcode" maxLength={80} required /></label>
        <button className={control}>{t("posSearch")}</button>
        {barcode && <button type="button" className={control} onClick={() => setBarcode("")}>{t("posClear")}</button>}
      </form>
      {products.data?.length === 0 && <p>{t("emptyRecords")}</p>}
      <ul className="divide-y divide-border">{products.data?.map((row) => <li key={row.id} className="grid gap-1 py-2">
        <strong>{row.name}</strong>
        <p>{row.barcode}{row.category && ` · ${row.category}`}</p>
        <p>{formatNpr(row.price_paisa, locale)} · {t("posStock", { count: row.stock })}</p>
      </li>)}</ul>
    </>}
    {(shops.isError || products.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
