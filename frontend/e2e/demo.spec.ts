import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("teacher demo opens only the teacher workspace", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    if (route.request().url().endsWith("/demo/switch-role/")) {
      expect(route.request().postDataJSON()).toEqual({ role: "teacher" });
      return route.fulfill({ json: { access: "teacher-access", refresh: "teacher-refresh" } });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("teacher");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await expect(page.getByRole("button", { name: "Teacher tools" })).toHaveAttribute("aria-pressed", "true");
  await expect(page.getByRole("button", { name: "Finance", exact: true })).toHaveCount(0);
});

test("student role moves to the portal without placing credentials in its URL", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/demo/switch-role/")) {
      expect(route.request().postDataJSON()).toEqual({ role: "student" });
      return route.fulfill({ json: { access: "student-access", refresh: "student-refresh" } });
    }
    if (path.endsWith("/children/")) {
      return route.fulfill({ json: [{ id: "demo-child", first_name: "Demo", last_name: "Student" }] });
    }
    return route.fulfill({ json: { balance: 0, attendance: {}, notices: [], exams: [] } });
  });
  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("student");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await expect(page.getByRole("heading", { name: "Family portal" })).toBeVisible();
  await expect(page).toHaveURL("http://localhost:5194/");
  await expect(page.getByRole("button", { name: "Messages" })).toHaveCount(0);
});
