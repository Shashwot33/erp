import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("accountant collects a credit invoice from the school counter", async ({ page }) => {
  let collected = false;
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/dev/role-login/")) {
      return route.fulfill({ json: { access: "demo", refresh: "demo-refresh" } });
    }
    if (path.endsWith("/fees/credit-bills/")) {
      return route.fulfill({ json: { results: collected ? [] : [{
        id: "credit-bill", invoice_id: "credit-invoice", customer_id: "guardian",
        student: "Maya", surname: "Shah", number: "INV-CREDIT", due: "1450", due_on: "2026-12-26",
      }] } });
    }
    if (path.endsWith("/fees/bills/")) return route.fulfill({ json: { results: [] } });
    if (path.endsWith("/fees/methods/")) return route.fulfill({ json: { results: [{ id: "cash", label: "Cash" }] } });
    if (path.endsWith("/finance/payments/") && route.request().method() === "POST") {
      expect(route.request().headers()["idempotency-key"]).toBeTruthy();
      expect(route.request().postDataJSON()).toEqual({
        customer_id: "guardian", method_id: "cash", amount: 1450,
        allocations: [{ invoice_id: "credit-invoice", amount: 1450 }],
      });
      collected = true;
      return route.fulfill({ json: { id: "payment", receipt_number: "RCT-CREDIT" } });
    }
    return route.fulfill({ json: { results: [] } });
  });

  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("accountant");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await page.getByRole("button", { name: "Fees", exact: true }).click();
  await page.getByRole("button", { name: "Maya Shah · INV-CREDIT" }).click();
  await page.getByRole("button", { name: "Take payment" }).click();
  await expect(page.getByText("RCT-CREDIT", { exact: true })).toBeVisible();
  await expect(page.getByRole("button", { name: "Maya Shah · INV-CREDIT" })).toHaveCount(0);
});
