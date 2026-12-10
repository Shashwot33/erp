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

test("teacher records paper homework and shares a review", async ({ page }) => {
  let handedIn = false;
  await page.route("**/api/v1/**", (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/dev/role-login/")) return route.fulfill({ json: { access: "demo", refresh: "demo" } });
    if (path.endsWith("/teacher/homework/")) return route.fulfill({
      json: [{ id: "assignment", title: "Number pairs", subject: "Math", due_on: "2026-12-15" }],
    });
    if (path.endsWith("/assignment/paper/")) {
      if (route.request().method() === "POST") {
        expect(route.request().postDataJSON()).toEqual({ student_id: "student" });
        handedIn = true;
        return route.fulfill({ status: 201, json: { id: "paper" } });
      }
      return route.fulfill({ json: handedIn ? [] : [{ id: "student", first_name: "Maya", last_name: "Shah", number: "7" }] });
    }
    if (path.endsWith("/submissions/")) return route.fulfill({
      json: handedIn ? [{
        id: "paper", first_name: "Maya", last_name: "Shah", student_number: "7",
        body: "", paper_received_on: "2026-12-10", version: 1,
      }] : [],
    });
    if (path.endsWith("/paper/review/")) {
      expect(route.request().postDataJSON()).toEqual({
        marks: "8.5", max_marks: "10", feedback: "Show your working.", version: 1,
      });
      return route.fulfill({ json: { id: "paper" } });
    }
    return route.fulfill({ json: [] });
  });

  await page.goto("/");
  await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption("teacher");
  await page.getByRole("button", { name: "Enter demo" }).click();
  await page.getByRole("combobox", { name: "Homework submissions", exact: true }).selectOption("assignment");
  await page.getByRole("combobox", { name: "Paper homework student", exact: true }).selectOption("student");
  await page.getByRole("button", { name: "Mark handed in" }).click();
  await expect(page.getByText("Paper handed in on 2026-12-10")).toBeVisible();
  await page.getByRole("spinbutton", { name: "Marks", exact: true }).fill("8.5");
  await page.getByRole("spinbutton", { name: "Maximum marks", exact: true }).fill("10");
  await page.getByRole("textbox", { name: "Feedback" }).fill("Show your working.");
  await page.getByRole("button", { name: "Share marks and feedback" }).click();
  await expect(page.getByText("Marks and feedback shared.")).toBeVisible();
});
