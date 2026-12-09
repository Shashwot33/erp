import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("opens a student record with attendance and fee balance", async ({ page }) => {
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/auth/login/")) {
      return route.fulfill({ json: { access: "example-access", refresh: "example-refresh" } });
    }
    if (path.endsWith("/students/")) {
      return route.fulfill({
        json: { results: [{ id: "student", first_name: "Demo", last_name: "Learner", number: "EXAMPLE-1", status: "active" }] },
      });
    }
    if (path.endsWith("/students/id-cards/")) {
      expect(route.request().postDataJSON()).toEqual({ student_ids: ["student"], layout: "card", language: "en" });
      return route.fulfill({ contentType: "application/pdf", body: "%PDF-1.7" });
    }
    if (path === "/api/v1/school/students/student/wallet/cards/") {
      return route.fulfill({ json: { id: "example-wallet-card" } });
    }
    if (path.endsWith("/record/")) {
      return route.fulfill({
        json: {
          academic_year: "Example year", class_name: "Grade 7", section: "A",
          attendance: { present: 18, absent: 2 }, fee_balance_paisa: "12500000",
          results: [], history: [], can_print_id: true, can_manage_wallet_card: true,
        },
      });
    }
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByLabel("Tenant slug (local development)").fill("pilot");
  await page.getByLabel("Email or phone").fill("teacher@example.test");
  await page.getByLabel("Password", { exact: true }).fill("fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "Demo Learner" }).click();
  await expect(page.getByText("Example year · Grade 7 · A")).toBeVisible();
  const downloaded = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download student ID card" }).click();
  expect((await downloaded).suggestedFilename()).toBe("student-id-card.pdf");
  await page.getByRole("button", { name: "Show or issue card" }).click();
  await expect(page.getByText("example-wallet-card", { exact: true })).toBeVisible();
  const panel = page.getByRole("main");
  await panel.getByRole("button", { name: "Attendance", exact: true }).last().click();
  await expect(panel.getByRole("heading", { name: "Attendance this month" })).toBeVisible();
  await expect(panel.getByText("18", { exact: true })).toBeVisible();
  await panel.getByRole("button", { name: "Fees", exact: true }).last().click();
  await expect(panel.getByText("Rs. 1,25,000.00")).toBeVisible();
});
