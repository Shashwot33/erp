import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("teacher can request a signed link for a clean homework attachment", async ({ page }) => {
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/dev/role-login/")) return route.fulfill({ json: { access: "demo", refresh: "demo" } });
    if (path.endsWith("/teacher/homework/")) return route.fulfill({
      json: [{ id: "assignment", title: "Number pairs", subject: "Math", due_on: "2026-12-15" }],
    });
    if (path.endsWith("/submissions/")) return route.fulfill({ json: [{
      id: "answer", first_name: "Maya", last_name: "Shah", student_number: "7",
      body: "", attachment_name: "answer.png", attachment_status: "clean",
    }, {
      id: "pending", first_name: "Amar", last_name: "Shah", student_number: "8",
      body: "", attachment_name: "pending.png", attachment_status: "pending",
    }] });
    if (path.endsWith("/answer/attachment/")) return route.fulfill({ json: { url: "https://files.test/signed" } });
    return route.fulfill({ json: [] });
  });
  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("teacher");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await page.getByRole("combobox", { name: "Homework submissions", exact: true }).selectOption("assignment");
  await expect(page.getByText("Attachment scan pending")).toBeVisible();
  await expect(page.getByRole("button", { name: "Prepare attachment pending.png" })).toHaveCount(0);
  await page.getByRole("button", { name: "Prepare attachment answer.png" }).click();
  await expect(page.getByRole("link", { name: "answer.png" })).toHaveAttribute("href", "https://files.test/signed");
});
