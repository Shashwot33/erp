import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useTranslation } from "react-i18next";

import { control } from "./controls";
import { formatNpr } from "./formatNpr";
import type { RequestApi } from "./useSession";

type Shop = { id: string; name: string };
type Receipt = { id: string; total_paisa: string; balance_tokens: string; credit_paisa?: string };
type CartLine = { product: Product; quantity: number };
type Product = { id: string; name: string; barcode: string; category: string; price_paisa: string; stock: number };

export function CanteenPos({ request }: { request: RequestApi }) {
  const { t, i18n } = useTranslation();
  const [shop, setShop] = useState("");
  const [barcode, setBarcode] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [card, setCard] = useState("");
  const [key, setKey] = useState(() => crypto.randomUUID());
  const client = useQueryClient();
  const root = "school/pos/shops/";
  const shops = useQuery({ queryKey: ["pos-shops"], queryFn: () => request<Shop[]>(root), retry: false });
  const activeShop = shop || shops.data?.[0]?.id || "";
  const products = useQuery({
    queryKey: ["pos-products", activeShop, barcode],
    queryFn: () => request<Product[]>(`${root}${activeShop}/products/${barcode ? `?barcode=${encodeURIComponent(barcode)}` : ""}`),
    enabled: Boolean(activeShop),
    retry: false,
  });
  const checkout = useMutation({
    mutationFn: () => request<Receipt>(`${root}${activeShop}/checkout/`, {
      card_id: card.trim(),
      idempotency_key: key,
      items: cart.map(({ product, quantity }) => ({ product_id: product.id, quantity })),
    }),
    onSuccess: () => {
      setCart([]);
      setCard("");
      setKey(crypto.randomUUID());
      void client.invalidateQueries({ queryKey: ["pos-products", activeShop] });
    },
  });
  function changeCart(next: CartLine[]) {
    setCart(next);
    setKey(crypto.randomUUID());
    checkout.reset();
  }
  function add(product: Product) {
    const found = cart.find((line) => line.product.id === product.id);
    if (!found) changeCart([...cart, { product, quantity: 1 }]);
    else changeCart(cart.map((line) => line === found ? { product, quantity: line.quantity + 1 } : line));
  }
  const total = cart.reduce((sum, line) => sum + BigInt(line.product.price_paisa) * BigInt(line.quantity), 0n);
  const locale = i18n.resolvedLanguage === "ne" ? "ne-NP" : "en-IN";
  return <section className="grid gap-4 rounded-lg border border-border bg-background p-5">
    <h1 className="text-xl font-semibold">{t("canteenPos")}</h1>
    {shops.data?.length === 0 && <p>{t("posNoShops")}</p>}
    {!!shops.data?.length && <>
      <label className="grid gap-2">{t("posShop")}
        <select className={control} value={activeShop} disabled={checkout.isPending} onChange={(event) => {
          setShop(event.currentTarget.value);
          setBarcode("");
          changeCart([]);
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
        <button type="button" className={control}
          disabled={checkout.isPending || (cart.find((line) => line.product.id === row.id)?.quantity ?? 0) >= Math.min(row.stock, 999)}
          onClick={() => add(row)}>{t("posAdd")}</button>
      </li>)}</ul>
    </>}
    {cart.length > 0 && <form className="grid gap-2" onSubmit={(event) => {
      event.preventDefault();
      checkout.mutate();
    }}>
      <h2 className="font-semibold">{t("posCart")}</h2>
      <ul>{cart.map(({ product, quantity }) => <li key={product.id} className="flex items-center gap-3">
        <span>{product.name} · {quantity}</span>
        <button type="button" className={control} disabled={checkout.isPending}
          onClick={() => changeCart(cart.filter((line) => line.product.id !== product.id))}>{t("posRemove")}</button>
      </li>)}</ul>
      <p>{formatNpr(total.toString(), locale)}</p>
      <label className="grid gap-2">{t("posCard")}<input className={control} value={card} maxLength={36}
        required autoComplete="off" disabled={checkout.isPending} onKeyDown={(event) => {
          if (event.key === "Enter") event.preventDefault();
        }} onChange={(event) => {
          setCard(event.currentTarget.value);
          setKey(crypto.randomUUID());
          checkout.reset();
        }} /></label>
      <button className={control} disabled={checkout.isPending}>{t("posCheckout")}</button>
    </form>}
    {checkout.data && <p role="status">
      {t("posReceipt", { id: checkout.data.id })} · {formatNpr(checkout.data.total_paisa, locale)}
      {checkout.data.credit_paisa && checkout.data.credit_paisa !== "0" && (
        <> · {t("posCreditAmount", { amount: formatNpr(checkout.data.credit_paisa, locale) })}</>
      )}
    </p>}
    {checkout.isError && <p role="alert">{t("requestFailed")}</p>}
    {(shops.isError || products.isError) && <p role="alert">{t("requestFailed")}</p>}
  </section>;
}
