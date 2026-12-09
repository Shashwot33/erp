import { expect, test } from "@playwright/test";

test.use({ baseURL: "http://localhost:5193" });

test("finds a guardian and opens the expiry watch", async ({ page }) => {
  const guardian = { id: "guardian-fixture", code: "G-01", first_name: "Demo", last_name: "Guardian" };
  await page.route("**/api/v1/**", async (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.endsWith("/auth/login/")) {
      return route.fulfill({ json: { access: "fixture-access", refresh: "fixture-refresh" } });
    }
    if (url.pathname.endsWith("/guardian/") && url.searchParams.get("q") === "9800") {
      return route.fulfill({ json: { results: [guardian] } });
    }
    if (url.pathname.endsWith("/guardian-fixture/")) {
      return route.fulfill({
        json: { ...guardian, contacts: [], children: [
          { id: "child-1", number: "S-01", first_name: "First", last_name: "Child" },
          { id: "child-2", number: "S-02", first_name: "Second", last_name: "Child" },
        ] },
      });
    }
    if (url.pathname.endsWith("/document-expiry/")) {
      return route.fulfill({ json: { results: [
        { id: "doc", title: "School record", first_name: "First", last_name: "Child", expires_on: "2027-01-05" },
      ] } });
    }
    return route.fulfill({ json: { results: [] } });
  });
  await page.goto("/");
  await page.getByLabel("Tenant slug (local development)").fill("pilot");
  await page.getByLabel("Email or phone").fill("admin@example.test");
  await page.getByLabel("Password", { exact: true }).fill("fixture");
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.getByRole("button", { name: "School directory" }).click();
  await page.getByRole("button", { name: "Guardians", exact: true }).click();
  await page.getByLabel("Search by name, record code, phone or email").fill("9800");
  await page.getByRole("button", { name: "Demo Guardian" }).click();
  await expect(page.getByText(/First Child · S-01/)).toBeVisible();
  await expect(page.getByText(/Second Child · S-02/)).toBeVisible();
  await page.getByRole("button", { name: "Documents expiring within 30 days" }).click();
  await expect(page.getByText(/School record/)).toBeVisible();
});
