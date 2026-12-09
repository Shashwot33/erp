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
    return route.fulfill({ json: { balance: 0, attendance: {}, notices: [], exams: [] } });
  });
  await page.goto("/");
  await expect(page.getByText("DEV MODE", { exact: true })).toBeVisible();
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
  await page.getByRole("button", { name: "Enter demo" }).click();
  await expect(page.getByRole("heading", { name: "Family portal" })).toBeVisible();
  await expect(page).toHaveURL("http://localhost:5194/");
  await expect(page.getByRole("button", { name: "Messages" })).toHaveCount(role === "parent" ? 1 : 0);
});


}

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
    ["admin", "Students"], ["principal", "Students"], ["coordinator", "Students"],
    ["accountant", "Finance"], ["super_admin", "Pilot tools"],
    ["canteen_vendor", "Demo profile"], ["gate_operator", "Demo profile"],
    ["nurse", "Demo profile"], ["receptionist", "Demo profile"],
  ] as const) {
    await picker.selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    await expect(page.getByRole("button", { name: landing, exact: true })).toHaveAttribute("aria-pressed", "true");
    await page.getByRole("button", { name: "Switch role" }).click();
    await expect(picker).toHaveValue(role);
  }
});
