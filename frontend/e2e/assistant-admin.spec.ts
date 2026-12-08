import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("staff ask a question and open the matching workflow", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/auth/login/")) {
      return route.fulfill({ json: { access: "staff-fixture", refresh: "staff-refresh" } });
    }
    if (path.endsWith("/assistant/ask/")) {
      expect(route.request().postDataJSON()).toEqual({ question: "Where do I mark attendance?", surface: "workspace" });
      return route.fulfill({
        json: { topic: "attendance", destination: "attendance", balance_paisa: null, attendance: null },
      });
    }
    if (path.endsWith("/attendance/scopes/")) return route.fulfill({ json: [] });
    return route.fulfill({ json: { results: [] } });
  });
  await page.goto("/");
  await page.getByLabel("Tenant slug (local development)").fill("pilot");
  await page.getByLabel("Email or phone").fill("teacher@example.test");
  await page.getByLabel("Password", { exact: true }).fill("fixture-password");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "AI Assistant" }).click();
  await page.getByRole("textbox", { name: "Your question" }).fill("Where do I mark attendance?");
  await page.getByRole("button", { name: "Send", exact: true }).click();
  await expect(page.getByRole("log")).toContainText("choose the class and date");
  await page.getByRole("button", { name: "Open in workspace" }).click();
  await expect(page.getByRole("button", { name: "Attendance", exact: true })).toHaveAttribute("aria-pressed", "true");
});
