import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("teacher demo opens only the teacher workspace", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    if (route.request().url().endsWith("/dev/role-login/")) {
      expect(route.request().postDataJSON()).toEqual({ role: "teacher" });
      return route.fulfill({ json: { access: "teacher-access", refresh: "teacher-refresh" } });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await expect(page.getByText("DEV MODE", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("teacher");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await expect(page.getByRole("button", { name: "Teacher tools" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Finance", exact: true })).toHaveCount(0);
});

for (const role of ["student", "parent"] as const) {
test(`${role} role moves to the portal without placing credentials in its URL`, async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/dev/role-login/")) {
      expect(route.request().postDataJSON()).toEqual({ role });
      return route.fulfill({ json: { access: "student-access", refresh: "student-refresh" } });
    }
    if (path.endsWith("/children/")) {
      return route.fulfill({ json: [{ id: "demo-child", first_name: "Demo", last_name: "Student" }] });
    }
    if (path.endsWith("/notify/inbox/")) return route.fulfill({ json: { results: [] } });
    if (path.endsWith("/notify/inbox/unread-count/")) return route.fulfill({ json: { unread_count: 0 } });
    if (path.endsWith("/methods/")) return route.fulfill({ json: { results: [] } });
    if (path.endsWith("/bills/") || path.endsWith("/payments/")) return route.fulfill({ json: [] });
    return route.fulfill({ json: { balance: 0, attendance: {}, notices: [], exams: [] } });
  });
  await page.goto("/");
  await expect(page.getByText("DEV MODE", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
  await page.getByRole("button", { name: "Enter demo" }).click();
  await expect(page.getByRole("heading", { name: "Family portal" })).toBeVisible();
  await expect(page).toHaveURL("http://localhost:5193/family/overview");
  await expect(page.getByRole("button", { name: "Messages" })).toHaveCount(role === "parent" ? 1 : 0);
  const fees = page.getByRole("navigation", { name: "Family portal" }).getByRole("button", { name: "Fees", exact: true });
  await fees.click();
  await expect(page).toHaveURL("http://localhost:5193/family/fees");
  await page.reload();
  await expect(fees).toHaveAttribute("aria-pressed", "true");
  await page.goBack();
  await expect(page).toHaveURL("http://localhost:5193/family/overview");
});


}

test.describe("one app offline", () => {
  test.use({ serviceWorkers: "allow" });

  test("opens the family sign-in from the installed app shell without a network", async ({ page, context }) => {
    await page.goto("/");
    await page.evaluate(async () => { await navigator.serviceWorker.ready; });
    await expect.poll(() => page.evaluate(() => navigator.serviceWorker.controller !== null)).toBe(true);
    await context.setOffline(true);
    await page.goto("/family");
    await expect(page.getByRole("combobox", { name: "Demo role", exact: true })).toBeVisible();
  });
});

test("each staff role has its own landing and the switcher remembers it", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/dev/role-login/")) return route.fulfill({ json: { access: "demo", refresh: "demo-refresh" } });
    if (path.endsWith("/students/") || path.includes("/finance/")) return route.fulfill({ json: { results: [] } });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  const picker = page.getByRole("combobox", { name: "Demo role", exact: true });
  for (const [role, landing] of [
    ["admin", "Students"], ["owner", "Students"], ["principal", "Students"], ["coordinator", "Students"],
    ["accountant", "Finance"], ["super_admin", "Pilot tools"],
    ["canteen_vendor", "Canteen POS"], ["gate_operator", "Gate check-in"],
    ["nurse", "Demo profile"], ["receptionist", "Demo profile"],
  ] as const) {
    await picker.selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    await expect(page.getByRole("button", { name: landing, exact: true })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Switch role" }).click();
    await expect(picker).toHaveValue(role);
  }
});

test("workspace URLs survive refresh and resolve only screens available to the signed-in role", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/dev/role-login/")) return route.fulfill({ json: { access: "demo", refresh: "demo-refresh" } });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("teacher");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await expect(page).toHaveURL(/\/workspace\/school\/teacher-tools$/);
  await page.getByRole("button", { name: "Attendance", exact: true }).click();
  await expect(page).toHaveURL(/\/workspace\/school\/attendance$/);
  await page.reload();
  await expect(page.getByRole("button", { name: "Attendance", exact: true })).toHaveAttribute("aria-pressed", "true");
  await page.goBack();
  await expect(page).toHaveURL(/\/workspace\/school\/teacher-tools$/);
  await page.goto("/workspace/school/finance");
  await expect(page).toHaveURL(/\/workspace\/school\/teacher-tools$/);
  await expect(page.getByRole("button", { name: "Finance", exact: true })).toHaveCount(0);
  await page.getByRole("button", { name: "Switch role" }).click();
  await page.reload();
  await expect(page.getByRole("combobox", { name: "Demo role", exact: true })).toBeVisible();
});

test("vendor finds a product by barcode and checks out", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/dev/role-login/")) {
      return route.fulfill({ json: { access: "demo", refresh: "demo-refresh" } });
    }
    if (url.pathname.endsWith("/pos/shops/")) {
      return route.fulfill({ json: [{ id: "canteen-fixture", name: "Canteen" }] });
    }
    if (url.pathname.endsWith("/checkout/")) {
      expect(route.request().postDataJSON()).toEqual({
        card_id: "00000000-0000-4000-8000-000000000001",
        idempotency_key: expect.any(String),
        items: [{ product_id: "sample", quantity: 1 }],
      });
      return route.fulfill({ json: { id: "sample-receipt", total_paisa: "2500", balance_tokens: "75" } });
    }
    if (url.pathname.endsWith("/products/") && url.searchParams.get("barcode") === "001234") {
      return route.fulfill({ json: [{
        id: "sample", name: "Notebook", barcode: "001234", price_paisa: "2500", stock: 12, category: "Stationery",
      }] });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("canteen_vendor");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await page.getByLabel("Product barcode").fill("001234");
  await page.getByLabel("Product barcode").press("Enter");
  await expect(page.getByText("Notebook", { exact: true })).toBeVisible();
  await expect(page.getByText(/Rs\. 25\.00.*12 in stock/)).toBeVisible();
  await page.getByRole("button", { name: "Add to cart" }).click();
  await page.getByLabel("Scan or enter student wallet card").fill("00000000-0000-4000-8000-000000000001");
  await page.getByLabel("Scan or enter student wallet card").press("Enter");
  await expect(page.getByRole("button", { name: "Charge wallet" })).toBeVisible();
  await page.getByRole("button", { name: "Charge wallet" }).click();
  await expect(page.getByRole("status")).toContainText("Receipt sample-receipt");
});

test("persists the admin display theme across reload", async ({ page }) => {
  await page.goto("/");
  const theme = page.getByRole("combobox", { name: "Theme", exact: true });
  await theme.selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await page.reload();
  await expect(theme).toHaveValue("dark");
  await theme.selectOption("light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

for (const [role, tokenRole, landing, path] of [
  ["teacher", "teacher", "Teacher tools", "/workspace/school/teacher-tools"],
  ["owner", "owner", "Students", "/workspace/school/students"],
  ["pilot", "super_admin", "Pilot tools", "/workspace/pilot"],
  ["gate_operator", "gate_operator", "Gate check-in", "/workspace/school/gate-desk"],
] as const) {
  test(`family portal can open the ${role} demo workspace`, async ({ page }) => {
    await page.route("**/api/v1/**", async (route) => {
      if (route.request().url().endsWith("/dev/role-login/")) {
        expect(route.request().postDataJSON()).toEqual({ role: tokenRole });
        return route.fulfill({ json: { access: "staff-demo-access", refresh: "staff-demo-refresh" } });
      }
      if (new URL(route.request().url()).pathname.endsWith("/students/")) {
        return route.fulfill({ json: { results: [] } });
      }
      return route.fulfill({ json: [] });
    });
    await page.goto("http://localhost:5194/");
    const picker = page.getByRole("combobox", { name: "Demo role", exact: true });
    await expect(picker.locator("option")).toHaveCount(14);
    await picker.selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    await expect(page.getByRole("button", { name: landing, exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page).toHaveURL(`http://localhost:5193${path}`);
  });
}
