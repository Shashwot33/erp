import { expect, test, type Page } from "@playwright/test";

const student = { id: "family-student", first_name: "Maya", last_name: "Shah" };

async function signIn(page: Page, url = "/") {
  await page.goto(url);
  await page.getByLabel("Tenant slug (local development)").fill("pilot");
  await page.getByLabel("Mobile number").fill("+9779800000000");
  await page.getByRole("button", { name: "Send code" }).click();
  await page.getByLabel("SMS verification code").fill("123456");
  await page.getByRole("button", { name: "Verify" }).click();
  await expect(page.getByRole("heading", { name: "Family portal" })).toBeVisible();
}

test.beforeEach(async ({ page }) => {
  let savedFilters: string | null = null;
  await page.route("**/api/v1/**", async (route) => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/notify/inbox/preferences/")) {
      if (route.request().method() === "POST") savedFilters = route.request().postDataJSON().query;
      return route.fulfill({ json: { query: savedFilters } });
    }
    if (path.endsWith("/auth/otp/request/")) return route.fulfill({ json: { challenge: "demo-otp" } });
    if (path.endsWith("/auth/otp/verify/")) return route.fulfill({ json: { access: "test-token", refresh: "test-refresh" } });
    if (path.endsWith("/children/")) return route.fulfill({ json: [student] });
    if (path.endsWith("/dashboard/")) return route.fulfill({
      json: {
        balance: 12500000, attendance: { present: 19 }, notices: [], exams: [],
        today: { attendance: "present", arrival: "2026-12-10T02:07:00Z", homework_due: 2 },
      },
    });
    if (path.endsWith("/notify/inbox/")) return route.fulfill({
      json: { results: [{ id: "welcome", subject: "Welcome", body: "Your school account is ready." }] },
    });
    if (path.endsWith("/assistant/ask/")) {
      expect(route.request().postDataJSON()).toMatchObject({ student_id: student.id, surface: "family" });
      return route.fulfill({ json: { topic: "balance", destination: "fees", balance_paisa: "12500000", attendance: null } });
    }
    if (path.endsWith("/bills/")) return route.fulfill({
      json: [{ id: "bill", number: "INV-1", due: 12500000, due_on: "2026-12-15" }],
    });
    if (path.endsWith("/payments/")) return route.fulfill({ json: [] });
    if (path.endsWith("/methods/")) return route.fulfill({ json: { results: [] } });
    if (path.endsWith("/results/")) return route.fulfill({
      json: [{ id: "exam-results", exam_name: "First term", score: 8600, grade_points: 350, passed: true }],
    });
    if (path.endsWith("/date-convert/")) return route.fulfill({ json: { bs: "2083-08-29", preferred_calendar: "BS" } });
    return route.fulfill({ status: 404, json: {} });
  });
});

test("signs in with SMS and shows the linked student", async ({ page }) => {
  await signIn(page);
  await expect(page.getByRole("option", { name: "Maya Shah" })).toHaveCount(1);
  await expect(page.getByRole("heading", { name: "This month’s attendance" })).toBeVisible();
  await expect(page.getByText("Homework due today: 2")).toBeVisible();
  await expect(page.getByText("Your school account is ready.")).toBeVisible();
});

test("shows outstanding fees in NPR", async ({ page }) => {
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Fees", exact: true }).click();
  await expect(page.getByText(/INV-1.*Rs\. 1,25,000\.00/)).toBeVisible();
});

test("shows school invoices beside prepaid purchases for the same month", async ({ page }) => {
  await page.route("**/wallet/", (route) => route.fulfill({
    json: { enabled: true, balance_tokens: "50", topups: [] },
  }));
  await page.route("**/wallet/statement/", (route) => route.fulfill({
    json: {
      month_bs: "2083-08", starts_on: "2026-11-17", ends_before: "2026-12-16", total_paisa: "5000",
      invoices: [{
        number: "INV-1", issued_on: "2026-12-09", total_paisa: "100000", paid_paisa: "3000", due_paisa: "97000",
        lines: [{ item: "Tuition", quantity: 1, unit_price_paisa: "100000", discount_paisa: "0", tax_paisa: "0", total_paisa: "100000" }],
      }],
      lines: [{ date: "2026-12-09", shop: "School store", item: "Notebook", quantity: 2, unit_price_paisa: "2500", total_paisa: "5000" }],
    },
  }));
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Wallet", exact: true }).click();
  await expect(page.getByText("INV-1")).toBeVisible();
  await expect(page.getByText(/Due Rs\. 970\.00/)).toBeVisible();
  await expect(page.getByText(/School store.*Notebook/)).toBeVisible();
});

test("shows credit and prepaid shares of a mixed wallet purchase", async ({ page }) => {
  await page.route("**/wallet/", (route) => route.fulfill({
    json: { enabled: true, balance_tokens: "0", outstanding_credit_tokens: "5", topups: [] },
  }));
  await page.route("**/wallet/statement/", (route) => route.fulfill({
    json: {
      month_bs: "2083-08", total_paisa: "1000", credit_total_paisa: "500", invoices: [], lines: [],
      credit_lines: [{ date: "2026-12-09", shop: "School store", item: "Notebook", quantity: 1,
        unit_price_paisa: "1500", total_paisa: "1500", prepaid_paisa: "1000", credit_paisa: "500" }],
    },
  }));
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Wallet", exact: true }).click();
  await expect(page.getByText("Outstanding wallet credit: 5 tokens")).toBeVisible();
  await expect(page.getByText(/Notebook.*Prepaid Rs\. 10\.00.*Credit Rs\. 5\.00/)).toBeVisible();
});

test("shows the guardian monthly credit invoice and paid balance", async ({ page }) => {
  await page.route("**/wallet/", (route) => route.fulfill({
    json: { enabled: true, balance_tokens: "0", outstanding_credit_tokens: "15", topups: [] },
  }));
  await page.route("**/wallet/credit-invoices/", (route) => route.fulfill({
    json: [{ number: "INV-CREDIT", issued_on: "2026-12-16", due_on: "2026-12-26",
      total_paisa: "2000", paid_paisa: "550", due_paisa: "1450",
      lines: [{ item: "Notebook", service_day: "2026-12-09", quantity: 2,
        unit_price_paisa: "1500", prepaid_paisa: "1000", total_paisa: "2000" }],
    }],
  }));
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Wallet", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Monthly wallet credit invoices" })).toBeVisible();
  await expect(page.getByText("Total Rs. 20.00 · Paid Rs. 5.50 · Due Rs. 14.50")).toBeVisible();
  await expect(page.getByText(/2026-12-09.*Notebook/)).toBeVisible();
});

test("a guardian can set a daily wallet limit and see the effective cap", async ({ page }) => {
  await page.route("**/wallet/", (route) => route.fulfill({
    json: { enabled: true, balance_tokens: "50", topups: [], can_edit_daily_limit: true },
  }));
  await page.route("**/wallet/daily-limit/", (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ limit_tokens: "30" });
      return route.fulfill({ json: { limit_tokens: "30", effective_limit_tokens: "20" } });
    }
    return route.fulfill({ json: { limit_tokens: null, effective_limit_tokens: "20" } });
  });
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Wallet", exact: true }).click();
  await page.getByLabel("Guardian limit in tokens").fill("३०");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Saved.", { exact: true })).toBeVisible();
  await expect(page.getByText("Effective daily limit · 20")).toBeVisible();
});

test("a guardian sees the school credit ceiling and saves a separate approval", async ({ page }) => {
  await page.route("**/wallet/", (route) => route.fulfill({
    json: { enabled: true, balance_tokens: "50", topups: [], can_edit_credit_limit: true },
  }));
  await page.route("**/wallet/credit-limit/", (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ limit_tokens: "40" });
      return route.fulfill({ json: { limit_tokens: "40", effective_limit_tokens: "40", school_ceiling_tokens: "80" } });
    }
    return route.fulfill({ json: { limit_tokens: "0", effective_limit_tokens: "0", school_ceiling_tokens: "80" } });
  });
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Wallet", exact: true }).click();
  await expect(page.getByText("School ceiling in tokens · 80")).toBeVisible();
  await page.getByLabel("Approve credit in tokens").fill("40");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await expect(page.getByText("Approved credit in tokens · 40")).toBeVisible();
});

for (const provider of ["esewa", "khalti"] as const) {
  test(`guardian pays a credit invoice with ${provider} and sees server confirmation`, async ({ page }) => {
    const checkout = "12345678-1234-1234-1234-123456789abc";
    const callback = `http://localhost:5193/family/wallet/payment/${checkout}?status=untrusted`;
    let confirmed = false;
    await page.route("**/wallet/", (route) => route.fulfill({
      json: { enabled: true, balance_tokens: "0", outstanding_credit_paisa: confirmed ? "0" : "2000",
        outstanding_credit_tokens: confirmed ? "0" : "20", topups: [] },
    }));
    await page.route("**/wallet/credit-invoices/", (route) => route.fulfill({
      json: [{ invoice_id: "invoice", number: "INV-CREDIT", issued_on: "2026-12-16", due_on: "2026-12-26",
        total_paisa: "2000", paid_paisa: confirmed ? "2000" : "0", due_paisa: confirmed ? "0" : "2000",
        lines: [], payment_providers: [provider] }],
    }));
    await page.route("**/credit-invoices/invoice/checkout/", (route) => {
      expect(route.request().postDataJSON()).toEqual({ provider });
      return route.fulfill({ json: {
        id: checkout, url: "https://payment.example.test/checkout",
        form_fields: provider === "esewa" ? { signature: "signed-form" } : {},
      } });
    });
    await page.route("https://payment.example.test/checkout", (route) => {
      expect(route.request().method()).toBe(provider === "esewa" ? "POST" : "GET");
      return route.fulfill({ status: 303, headers: { location: callback } });
    });
    await page.route(`**/credit-checkouts/${checkout}/confirm/`, (route) => {
      expect(route.request().postDataJSON()).toEqual({});
      confirmed = true;
      return route.fulfill({ json: { status: "paid" } });
    });
    await signIn(page, "http://localhost:5193/family");
    await page.getByRole("navigation").getByRole("button", { name: "Wallet", exact: true }).click();
    await page.getByRole("button", { name: provider === "esewa" ? "Pay with eSewa" : "Pay with Khalti" }).click();
    await expect(page.getByText("Payment confirmed. Your wallet credit balance has been updated.")).toBeVisible();
    await expect(page.getByText("Total Rs. 20.00 · Paid Rs. 20.00 · Due Rs. 0.00")).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`/payment/${checkout}$`));
  });
}

test("shows published results", async ({ page }) => {
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Results" }).click();
  await expect(page.getByRole("heading", { name: "First term" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Download report card" })).toBeVisible();
});

test("asks about family fees and opens the matching workflow", async ({ page }) => {
  await signIn(page);
  await page.getByRole("button", { name: "AI Assistant" }).click();
  await page.getByRole("button", { name: "How much is due in fees?" }).click();
  await expect(page.getByRole("log")).toContainText("Rs. 1,25,000.00");
  await page.getByRole("button", { name: "Open in portal" }).click();
  await expect(page.getByText(/INV-1.*Rs\. 1,25,000\.00/)).toBeVisible();
});

test.describe("offline shell", () => {
  test.use({ serviceWorkers: "allow" });

  test("opens the sign-in shell without a network connection", async ({ page, context }) => {
    await page.goto("/");
    await page.evaluate(() => navigator.serviceWorker.ready.then(() => true));
    await page.waitForFunction(() => Boolean(navigator.serviceWorker.controller));
    await context.setOffline(true);
    await page.reload();
    await expect(page.getByRole("heading", { name: "Parent sign in" })).toBeVisible();
  });
});


test("saves the account SMS preference", async ({ page }) => {
  await page.route("**/api/v1/school/portal/notification-preferences/", async (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ sms: false, email: true });
      return route.fulfill({ json: { sms: false, email: true } });
    }
    return route.fulfill({ json: { sms: true, email: true } });
  });
  await signIn(page);
  await page.getByRole("button", { name: "Notification preferences", exact: true }).click();
  const sms = page.getByRole("checkbox", { name: "SMS reminders" });
  await expect(sms).toBeChecked();
  await sms.click();
  await expect(page.getByText("Preferences saved.")).toBeVisible();
  await expect(sms).not.toBeChecked();
  await expect(page.getByRole("checkbox", { name: "Email reminders" })).toBeChecked();
});

test("submits a homework answer and shows the saved status", async ({ page }) => {
  let submitted = false;
  await page.route("**/api/v1/school/portal/children/*/homework/**", async (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().postDataJSON()).toEqual({ body: "My homework answer" });
      submitted = true;
      return route.fulfill({ status: 201, json: { id: "submitted-work" } });
    }
    return route.fulfill({ json: [{
      id: "assignment", title: "Number pairs", instructions: "Find three pairs.",
      due_on: "2026-12-15", subject: "Mathematics", file_id: null,
      can_submit: !submitted, submitted_at: submitted ? "2026-12-14T07:00:00Z" : null,
      submitted_late: submitted ? false : null,
    }] });
  });
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Homework", exact: true }).click();
  await page.getByLabel("Your answer").fill("My homework answer");
  await page.getByRole("button", { name: "Submit homework" }).click();
  await expect(page.getByText("Submitted", { exact: true })).toBeVisible();
});

test("submits a homework photo without a text answer", async ({ page }) => {
  let submitted = false;
  await page.route("**/api/v1/school/portal/children/*/homework/**", async (route) => {
    if (route.request().method() === "POST") {
      expect(route.request().headers()["content-type"]).toContain("multipart/form-data");
      expect(route.request().postData()).toContain('filename="answer.png"');
      submitted = true;
      return route.fulfill({ status: 201, json: { id: "photo" } });
    }
    return route.fulfill({ json: [{
      id: "assignment", title: "Number pairs", instructions: "Upload your worksheet.",
      due_on: "2026-12-15", subject: "Mathematics", file_id: null, can_submit: !submitted,
      can_submit_file: !submitted, submitted_at: submitted ? "2026-12-14T07:00:00Z" : null,
      submitted_late: submitted ? false : null,
    }] });
  });
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Homework", exact: true }).click();
  await page.getByLabel("Attach a homework photo or PDF").setInputFiles({
    name: "answer.png", mimeType: "image/png", buffer: Buffer.from("test photo"),
  });
  await page.getByRole("button", { name: "Submit homework" }).click();
  await expect(page.getByText("Submitted", { exact: true })).toBeVisible();
});

test("shows the linked student's assigned bus and latest position", async ({ page }) => {
  await page.route("**/api/v1/school/portal/children/*/bus/", (route) => route.fulfill({
    json: {
      bus: "Example bus", stop: "Example stop", active: true,
      latitude: "27.700000", longitude: "85.300000", seen_at: new Date().toISOString(),
    },
  }));
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Bus tracker", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Example bus" })).toBeVisible();
  await expect(page.getByText(/Example stop/)).toBeVisible();
  await expect(page.getByText("27.700000, 85.300000")).toBeVisible();
});

test("applies the family portal display theme", async ({ page }) => {
  await signIn(page);
  const theme = page.getByRole("combobox", { name: "Theme", exact: true });
  await theme.selectOption("dark");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
  await theme.selectOption("light");
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
});

test("family homework shows the paper receipt and published review", async ({ page }) => {
  await page.route("**/api/v1/school/portal/children/*/homework/**", (route) => route.fulfill({
    json: [{
      id: "assignment", title: "Number pairs", instructions: "Find three pairs.",
      due_on: "2026-12-15", subject: "Mathematics", file_id: null,
      can_submit: false, submitted_at: "2026-12-10T07:00:00Z", submitted_late: false,
      paper_received_on: "2026-12-10", marks: "8.50", max_marks: "10.00", feedback: "Show your working.",
    }],
  }));
  await signIn(page);
  await page.getByRole("navigation").getByRole("button", { name: "Homework", exact: true }).click();
  await expect(page.getByText("Paper handed in on 2026-12-10")).toBeVisible();
  await expect(page.getByText("Marks: 8.5 / 10")).toBeVisible();
  await expect(page.getByText("Feedback: Show your working.")).toBeVisible();
});

for (const role of ["student", "parent"] as const) {
  test(`${role} can mark an opened homework review unread again`, async ({ page }) => {
    const notification = "be3c2e6d-45f5-48e3-a4b6-0160d0014bb1";
    const reviewPath = `/family/homework/review/${notification}`;
    let readAt: string | null = null;
    let reviewOpened = false;
    await page.route("**/api/v1/**", (route) => {
      const url = new URL(route.request().url());
      const path = url.pathname;
      if (path.endsWith("/dev/role-login/")) {
        expect(route.request().postDataJSON()).toEqual({ role });
        return route.fulfill({ json: { access: role, refresh: "demo-refresh" } });
      }
      if (path.endsWith("/children/")) return route.fulfill({
        json: role === "parent" ? [{ id: "sibling", first_name: "Amar", last_name: "Shah" }, student] : [student],
      });
      if (path.endsWith("/dashboard/")) return route.fulfill({
        json: { balance: 0, attendance: {}, notices: [], exams: [] },
      });
      if (path.endsWith("/notify/inbox/")) return route.fulfill({
        json: { results: readAt && url.searchParams.get("filter") === "unread" ? [] : [{
          id: notification, template_code: "homework-review-shared", subject: "Homework reviewed",
          body: "Open Homework to view it.", read_at: readAt,
        }] },
      });
      if (path.endsWith("/notify/inbox/unread-count/")) return route.fulfill({
        json: { unread_count: readAt ? 0 : 1 },
      });
      if (path.endsWith("/notify/inbox/bulk-unread/")) {
        expect(route.request().method()).toBe("POST");
        expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
        expect(route.request().postDataJSON()).toEqual({ message_ids: [notification], with_undo: true });
        readAt = null;
        return route.fulfill({ json: { undo_token: "single-unread" } });
      }
      if (path.endsWith(`/notify/inbox/${notification}/read/`)) {
        expect(route.request().method()).toBe("POST");
        expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
        expect(reviewOpened).toBe(true);
        readAt ??= "2026-12-10T08:00:00Z";
        return route.fulfill({ json: { read_at: readAt } });
      }
      if (path.endsWith(`/homework/reviews/notifications/${notification}/`)) {
        expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
        reviewOpened = true;
        return route.fulfill({ json: {
          title: "Number pairs", first_name: "Maya", last_name: "Shah",
          marks: "8.50", max_marks: "10.00", feedback: "Show your working.",
        } });
      }
      return route.fallback();
    });
    await page.goto(role === "parent" ? "http://localhost:5193/family" : "/");
    await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    if (role === "parent") await expect(page.getByRole("combobox", { name: "Student", exact: true })).toHaveValue("sibling");
    await expect(page.getByText("1 unread notification", { exact: true })).toBeVisible();
    await expect(page.getByRole("listitem").getByText("Unread", { exact: true })).toBeVisible();
    await page.getByRole("link", { name: "Homework reviewed" }).click();
    await expect(page).toHaveURL(new RegExp(reviewPath + "$"));
    await expect(page.getByRole("heading", { name: "Number pairs" })).toBeVisible();
    await expect(page.getByText("Maya Shah", { exact: true })).toBeVisible();
    await expect(page.getByText("Marks: 8.5 / 10")).toBeVisible();
    await expect(page.getByText("Feedback: Show your working.")).toBeVisible();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await page.reload();
    await expect(page.getByRole("heading", { name: "Number pairs" })).toBeVisible();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Overview" }).click();
    await expect(page.getByRole("link", { name: "Homework reviewed" })).toBeVisible();
    await expect(page.getByRole("listitem").getByText("Unread", { exact: true })).toHaveCount(0);
    const filters = page.getByRole("group", { name: "Filter school updates" });
    await filters.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByText("No unread notifications.", { exact: true })).toBeVisible();
    await filters.getByRole("button", { name: "All", exact: true }).click();
    await page.getByRole("button", { name: "Mark as unread", exact: true }).click();
    await expect(page.getByText("1 unread notification", { exact: true })).toBeVisible();
    await expect(page.getByRole("button", { name: "Mark as unread", exact: true })).toHaveCount(0);
    await filters.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByRole("link", { name: "Homework reviewed" })).toBeVisible();
    await page.getByRole("link", { name: "Homework reviewed" }).click();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
  });
}

for (const role of ["student", "parent"] as const) {
  test(`${role} filters unread school updates across pages and clears the filter with mark all`, async ({ page }) => {
    let readAt: string | null = null;
    await page.route("**/api/v1/notify/inbox/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/preferences/")) return route.fallback();
      const path = url.pathname;
      if (path.endsWith("/read-all/")) {
        expect(route.request().method()).toBe("POST");
        expect(route.request().headers().authorization).toBe(`Bearer ${role}-access`);
        expect(route.request().postDataJSON()).toEqual({ with_undo: true });
        readAt = "2026-12-10T08:00:00Z";
        return route.fulfill({ json: { undo_token: "read-all-undo" } });
      }
      if (path.endsWith("/bulk-undo/")) {
        expect(route.request().postDataJSON()).toEqual({ undo_token: "read-all-undo" });
        readAt = null;
        return route.fulfill({ status: 204 });
      }
      if (path.endsWith("/unread-count/")) return route.fulfill({
        json: { unread_count: readAt ? 0 : 2 },
      });
      const olderPage = url.searchParams.get("page") === "2";
      const unreadOnly = url.searchParams.get("filter") === "unread";
      if (unreadOnly && readAt && olderPage) return route.fulfill({ status: 404, json: {} });
      const messages = olderPage
        ? [{ id: "older", subject: "Earlier school update", body: "A school notice.", read_at: readAt }]
        : [
          { id: "homework", subject: "Homework reviewed", body: "Marks are available.", template_code: "homework-review-shared", read_at: readAt },
          { id: "read", subject: "Already read announcement", body: "A previous update.", read_at: "2026-12-09T08:00:00Z" },
        ];
      return route.fulfill({ json: {
        next: olderPage || (unreadOnly && readAt) ? null : "?page=2", previous: olderPage ? "?page=1" : null,
        results: unreadOnly ? messages.filter((message) => message.read_at === null) : messages,
      } });
    });
    await page.route("**/api/v1/dev/role-login/", (route) => {
      expect(route.request().postDataJSON()).toEqual({ role });
      return route.fulfill({ json: { access: `${role}-access`, refresh: "demo-refresh" } });
    });
    await page.goto(role === "parent" ? "http://localhost:5193/family" : "/");
    await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    const filters = page.getByRole("group", { name: "Filter school updates" });
    await expect(filters.getByRole("button", { name: "All", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("Already read announcement")).toBeVisible();
    await page.getByRole("button", { name: "Next updates" }).click();
    await expect(page.getByText("Earlier school update")).toBeVisible();
    await filters.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(filters.getByRole("button", { name: "Unread", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("link", { name: "Homework reviewed" })).toBeVisible();
    await expect(page.getByText("Already read announcement")).toHaveCount(0);
    await page.getByRole("button", { name: "Next updates" }).click();
    await expect(page.getByText("Earlier school update")).toBeVisible();
    const markAll = page.getByRole("button", { name: "Mark all as read" });
    await markAll.click();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await expect(page.getByText("No unread notifications.", { exact: true })).toBeVisible();
    await expect(page.getByText("Earlier school update")).toHaveCount(0);
    await expect(markAll).toBeDisabled();
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "Homework reviewed" })).toBeVisible();
    await expect(page.getByText("Already read announcement")).toHaveCount(0);
    await page.getByRole("button", { name: "Next updates" }).click();
    await expect(page.getByText("Earlier school update")).toBeVisible();
    await markAll.click();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await filters.getByRole("button", { name: "All", exact: true }).click();
    await expect(page.getByRole("link", { name: "Homework reviewed" })).toBeVisible();
    await expect(page.getByText("Already read announcement")).toBeVisible();
    await page.reload();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
  });
}

for (const role of ["student", "parent"] as const) {
  test(`${role} can undo individual archive, restore, read and unread actions`, async ({ page }) => {
    let archivedAt: string | null = null;
    let readAt: string | null = null;
    let previous: { archivedAt: string | null; readAt: string | null } = { archivedAt, readAt };
    await page.route("**/api/v1/dev/role-login/", (route) => {
      expect(route.request().postDataJSON()).toEqual({ role });
      return route.fulfill({ json: { access: role, refresh: "demo-refresh" } });
    });
    await page.route("**/api/v1/notify/inbox/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/preferences/")) return route.fallback();
      const path = url.pathname;
      expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
      if (path.endsWith("/unread-count/")) return route.fulfill({
        json: { unread_count: archivedAt || readAt ? 0 : 1 },
      });
      const action = path.match(/\/bulk-(archive|restore|read|unread)\/$/)?.[1];
      if (action) {
        expect(route.request().method()).toBe("POST");
        expect(route.request().postDataJSON()).toEqual({ message_ids: ["school-update"], with_undo: true });
        previous = { archivedAt, readAt };
        if (action === "archive" || action === "restore") archivedAt = action === "archive" ? "2026-12-10T08:00:00Z" : null;
        else readAt = action === "read" ? "2026-12-10T07:00:00Z" : null;
        return route.fulfill({ json: { undo_token: "single-update" } });
      }
      if (path.endsWith("/bulk-undo/")) {
        expect(route.request().postDataJSON()).toEqual({ undo_token: "single-update" });
        ({ archivedAt, readAt } = previous);
        return route.fulfill({ status: 204 });
      }
      const filter = url.searchParams.get("filter");
      const show = filter === "archived" ? !!archivedAt : !archivedAt && (filter !== "unread" || !readAt);
      return route.fulfill({ json: {
        results: show ? [{
          id: "school-update", subject: "School assembly", body: "Assembly starts at 9.",
          read_at: readAt, archived_at: archivedAt,
        }] : [],
      } });
    });
    await page.goto(role === "parent" ? "http://localhost:5193/family" : "/");
    await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    const filters = page.getByRole("group", { name: "Filter school updates" });
    const update = page.getByText("School assembly", { exact: true });
    const undo = page.getByRole("button", { name: "Undo", exact: true });
    const expectUnread = (count: number) => expect(page.getByText(
      count === 1 ? "1 unread notification" : "0 unread notifications", { exact: true },
    )).toBeVisible();
    await expect(update).toBeVisible();
    await page.getByRole("button", { name: "Archive", exact: true }).click();
    await expect(update).toHaveCount(0);
    await expectUnread(0);
    await undo.click();
    await expect(update).toBeVisible();
    await expectUnread(1);
    await page.getByRole("button", { name: "Archive", exact: true }).click();
    await filters.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByText("No unread notifications.", { exact: true })).toBeVisible();
    await filters.getByRole("button", { name: "Archived", exact: true }).click();
    await expect(update).toBeVisible();
    await expect(page.getByText("Assembly starts at 9.", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Restore", exact: true }).click();
    await expect(page.getByText("No archived notifications.", { exact: true })).toBeVisible();
    await expectUnread(1);
    await undo.click();
    await expect(update).toBeVisible();
    await expectUnread(0);
    await page.getByRole("button", { name: "Restore", exact: true }).click();
    await expectUnread(1);
    await filters.getByRole("button", { name: "Unread", exact: true }).click();
    const markRead = page.getByRole("button", { name: "Mark as read", exact: true });
    await markRead.click();
    await expect(page.getByText("No unread notifications.", { exact: true })).toBeVisible();
    await undo.click();
    await expect(update).toBeVisible();
    await expectUnread(1);
    await markRead.click();
    await expectUnread(0);
    await filters.getByRole("button", { name: "All", exact: true }).click();
    await page.getByRole("button", { name: "Mark as unread", exact: true }).click();
    await expectUnread(1);
    await filters.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(update).toBeVisible();
    await undo.click();
    await expect(page.getByText("No unread notifications.", { exact: true })).toBeVisible();
    await expectUnread(0);
  });
}

for (const role of ["student", "parent"] as const) {
  test(`${role} archives and restores selected notifications together`, async ({ page }) => {
    const archived = new Set<string>();
    let lastUndo = "";
    const items = [
      { id: "one", subject: "Assembly", body: "First update.", read_at: null },
      { id: "two", subject: "Homework", body: "Second update.", read_at: "2026-12-10T07:00:00Z" },
      { id: "three", subject: "School calendar", body: "Third update.", read_at: null },
    ];
    await page.route("**/api/v1/dev/role-login/", (route) => {
      expect(route.request().postDataJSON()).toEqual({ role });
      return route.fulfill({ json: { access: role, refresh: "demo-refresh" } });
    });
    await page.route("**/api/v1/notify/inbox/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/preferences/")) return route.fallback();
      expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
      if (url.pathname.endsWith("/unread-count/")) return route.fulfill({
        json: { unread_count: items.filter((item) => !item.read_at && !archived.has(item.id)).length },
      });
      if (url.pathname.endsWith("/bulk-undo/")) {
        expect(route.request().postDataJSON()).toEqual({ undo_token: lastUndo });
        if (lastUndo === "restore-undo") {
          archived.add("one");
          archived.add("two");
        } else archived.clear();
        return route.fulfill({ status: 204 });
      }
      if (url.pathname.endsWith("/bulk-archive/") || url.pathname.endsWith("/bulk-restore/")) {
        const archive = url.pathname.endsWith("/bulk-archive/");
        expect(route.request().method()).toBe("POST");
        expect(route.request().postDataJSON()).toEqual({ message_ids: ["one", "two"], with_undo: true });
        for (const id of ["one", "two"]) {
          if (archive) archived.add(id);
          else archived.delete(id);
        }
        lastUndo = archive ? "archive-undo" : "restore-undo";
        return route.fulfill({ json: { undo_token: lastUndo } });
      }
      if (route.request().method() !== "GET") return route.fulfill({ status: 405 });
      const filter = url.searchParams.get("filter");
      const olderPage = url.searchParams.get("page") === "2";
      const filtered = items.filter((item) =>
        filter === "archived" ? archived.has(item.id) : !archived.has(item.id) && (filter !== "unread" || !item.read_at),
      );
      return route.fulfill({ json: {
        results: olderPage ? filtered.slice(2) : filtered.slice(0, 2),
        next: !olderPage && filtered.length > 2 ? "?page=2" : null,
        previous: olderPage ? "?page=1" : null,
      } });
    });
    await page.goto(role === "parent" ? "http://localhost:5193/family" : "/");
    await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    const archiveSelected = page.getByRole("button", { name: "Archive selected" });
    const selectAll = page.getByRole("checkbox", { name: "Select all", exact: true });
    const assembly = page.getByRole("checkbox", { name: "Select Assembly" });
    const homework = page.getByRole("checkbox", { name: "Select Homework" });
    await expect(archiveSelected).toBeDisabled();
    await assembly.check();
    await expect(selectAll).toHaveJSProperty("indeterminate", true);
    await selectAll.click();
    await expect(assembly).toBeChecked();
    await expect(homework).toBeChecked();
    await selectAll.click();
    await expect(assembly).not.toBeChecked();
    await expect(homework).not.toBeChecked();
    await expect(archiveSelected).toBeDisabled();
    await selectAll.click();
    await page.getByRole("button", { name: "Next updates" }).click();
    await expect(page.getByRole("checkbox", { name: "Select School calendar" })).not.toBeChecked();
    await expect(selectAll).not.toBeChecked();
    await page.getByRole("button", { name: "Previous updates" }).click();
    await expect(assembly).not.toBeChecked();
    await selectAll.click();
    await archiveSelected.click();
    await expect(page.getByRole("checkbox", { name: "Select Assembly" })).toHaveCount(0);
    await expect(page.getByRole("checkbox", { name: "Select School calendar" })).toBeVisible();
    await expect(page.getByText("1 unread notification", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(assembly).toBeVisible();
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    await selectAll.click();
    await archiveSelected.click();
    await page.getByRole("button", { name: "Archived", exact: true }).click();
    await expect(selectAll).not.toBeChecked();
    await selectAll.click();
    await expect(assembly).toBeChecked();
    await expect(homework).toBeChecked();
    await selectAll.click();
    await expect(assembly).not.toBeChecked();
    await expect(homework).not.toBeChecked();
    await expect(page.getByRole("button", { name: "Restore selected" })).toBeDisabled();
    await selectAll.click();
    await page.getByRole("button", { name: "Restore selected" }).click();
    await expect(page.getByText("No archived notifications.")).toBeVisible();
    await expect(selectAll).toHaveCount(0);
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByRole("checkbox", { name: "Select Assembly" })).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "Select Homework" })).toHaveCount(0);
    await page.getByRole("button", { name: "Undo", exact: true }).click();
    await expect(assembly).toHaveCount(0);
    await expect(page.getByText("1 unread notification", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Archived", exact: true }).click();
    await expect(assembly).toBeVisible();
    await expect(homework).toBeVisible();
  });
}

for (const role of ["student", "parent"] as const) {
  test(`${role} marks selected notifications read and unread together`, async ({ page }) => {
    const readAt = "2026-12-10T07:00:00Z";
    let previous: (string | null)[] = [];
    let lastToken = "";
    const items = [
      { id: "one", subject: "Assembly", body: "First update.", read_at: null as string | null },
      { id: "two", subject: "Homework", body: "Second update.", read_at: null as string | null },
      { id: "three", subject: "School calendar", body: "Third update.", read_at: readAt },
    ];
    await page.route("**/api/v1/dev/role-login/", (route) => {
      expect(route.request().postDataJSON()).toEqual({ role });
      return route.fulfill({ json: { access: role, refresh: "demo-refresh" } });
    });
    await page.route("**/api/v1/notify/inbox/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/preferences/")) return route.fallback();
      expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
      if (url.pathname.endsWith("/unread-count/")) return route.fulfill({
        json: { unread_count: items.filter((item) => !item.read_at).length },
      });
      if (url.pathname.endsWith("/bulk-undo/")) {
        expect(route.request().postDataJSON()).toEqual({ undo_token: lastToken });
        items.slice(0, 2).forEach((item, index) => { item.read_at = previous[index]; });
        return route.fulfill({ status: 204 });
      }
      const markRead = url.pathname.endsWith("/bulk-read/");
      if (markRead || url.pathname.endsWith("/bulk-unread/")) {
        expect(route.request().method()).toBe("POST");
        expect(route.request().postDataJSON()).toEqual({ message_ids: ["one", "two"], with_undo: true });
        previous = items.slice(0, 2).map((item) => item.read_at);
        lastToken = markRead ? "read-undo" : "unread-undo";
        for (const item of items.slice(0, 2)) item.read_at = markRead ? readAt : null;
        return route.fulfill({ json: { undo_token: lastToken } });
      }
      if (route.request().method() !== "GET") return route.fulfill({ status: 405 });
      return route.fulfill({ json: {
        results: url.searchParams.get("filter") === "unread" ? items.filter((item) => !item.read_at) : items,
      } });
    });
    await page.goto(role === "parent" ? "http://localhost:5193/family" : "/");
    await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    const unread = page.getByRole("button", { name: "Unread", exact: true });
    const markSelectedRead = page.getByRole("button", { name: "Mark selected as read", exact: true });
    const markSelectedUnread = page.getByRole("button", { name: "Mark selected as unread", exact: true });
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    await unread.click();
    await expect(markSelectedRead).toBeDisabled();
    await page.getByRole("checkbox", { name: "Select all", exact: true }).check();
    await expect(markSelectedUnread).toBeDisabled();
    await markSelectedRead.click();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await expect(page.getByText("No unread notifications.")).toBeVisible();
    const undo = page.getByRole("button", { name: "Undo", exact: true });
    await undo.click();
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    await page.getByRole("checkbox", { name: "Select all", exact: true }).check();
    await markSelectedRead.click();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "All", exact: true }).click();
    await page.getByRole("checkbox", { name: "Select Assembly" }).check();
    await page.getByRole("checkbox", { name: "Select Homework" }).check();
    await expect(markSelectedRead).toBeDisabled();
    await markSelectedUnread.click();
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
    await unread.click();
    await expect(page.getByRole("checkbox", { name: "Select Assembly" })).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "Select Homework" })).toBeVisible();
    await expect(page.getByRole("checkbox", { name: "Select School calendar" })).toHaveCount(0);
    await undo.click();
    await expect(page.getByText("0 unread notifications", { exact: true })).toBeVisible();
    await expect(page.getByText("No unread notifications.")).toBeVisible();
    await expect(undo).toHaveCount(0);
  });
}

for (const role of ["student", "parent"] as const) {
  test(`${role} combines notification types with search, dates, sorting, and inbox filters`, async ({ page }) => {
    const messages = [
      { id: "title", subject: "Assembly schedule", body: "Starts at nine.", read_at: null, archived: false, date: "2026-12-10" },
      { id: "body", subject: "Friday reminder", body: "Bring your assembly pass.", read_at: "2026-12-10", archived: false, date: "2026-12-11", template_code: "homework-review-shared" },
      { id: "archived", subject: "Last term", body: "Previous assembly details.", read_at: null, archived: true, date: "2026-12-11", template_code: "homework-review-shared" },
      { id: "archived-later", subject: "Archived reminder", body: "An assembly follow-up.", read_at: "2026-12-12", archived: true, date: "2026-12-12" },
      { id: "other", subject: "School calendar", body: "Earlier assembly details.", read_at: null, archived: false, date: "2026-12-01" },
    ];
    await page.route("**/api/v1/dev/role-login/", (route) => {
      expect(route.request().postDataJSON()).toEqual({ role });
      return route.fulfill({ json: { access: role, refresh: "demo-refresh" } });
    });
    await page.route("**/api/v1/notify/inbox/**", (route) => {
      const url = new URL(route.request().url());
      if (url.pathname.endsWith("/preferences/")) return route.fallback();
      expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
      if (url.pathname.endsWith("/unread-count/")) return route.fulfill({ json: { unread_count: 2 } });
      const search = url.searchParams.get("search")?.toLowerCase() ?? "";
      const filter = url.searchParams.get("filter");
      const type = url.searchParams.get("type");
      const period = url.searchParams.get("period");
      const periodStart = { today: "2026-12-11", last_7_days: "2026-12-05", last_30_days: "2026-11-12" };
      const from = period ? periodStart[period as keyof typeof periodStart] : url.searchParams.get("from_date");
      const to = period ? "2026-12-11" : url.searchParams.get("to_date");
      const filtered = messages.filter((item) =>
        item.archived === (filter === "archived") && (filter !== "unread" || !item.read_at) &&
        (!type || (item.template_code === "homework-review-shared") === (type === "homework")) &&
        (!from || item.date >= from) && (!to || item.date <= to) &&
        (item.subject.toLowerCase().includes(search) || item.body.toLowerCase().includes(search)),
      );
      const oldest = url.searchParams.get("sort") === "oldest";
      filtered.sort((left, right) => oldest ? left.date.localeCompare(right.date) : right.date.localeCompare(left.date));
      const secondPage = url.searchParams.get("page") === "2";
      return route.fulfill({ json: {
        results: secondPage ? filtered.slice(2) : filtered.slice(0, 2),
        next: !secondPage && filtered.length > 2 ? "?page=2" : null,
      } });
    });
    await page.goto(role === "parent" ? "http://localhost:5193/family" : "/");
    await page.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
    await page.getByRole("button", { name: "Enter demo" }).click();
    await page.getByRole("button", { name: "Next updates" }).click();
    await expect(page.getByText("School calendar")).toBeVisible();
    const search = page.getByRole("searchbox", { name: "Search school updates" });
    const sort = page.getByRole("combobox", { name: "Sort school updates" });
    const type = page.getByRole("combobox", { name: "Notification type" });
    await expect(sort).toHaveValue("newest");
    const from = page.getByLabel("From date", { exact: true });
    const to = page.getByLabel("To date", { exact: true });
    await search.fill("  aSsEmBlY  ");
    await from.fill("2026-12-10");
    await to.fill("2026-12-11");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    const assemblyResults = page.getByText(/^(Assembly schedule|Friday reminder)$/);
    await expect(assemblyResults).toHaveText(["Friday reminder", "Assembly schedule"]);
    await sort.selectOption("oldest");
    await expect(assemblyResults).toHaveText(["Assembly schedule", "Friday reminder"]);
    await type.selectOption("homework");
    await expect(assemblyResults).toHaveText(["Friday reminder"]);
    await expect(page.getByText("School calendar")).toHaveCount(0);
    await expect(page.getByRole("button", { name: "Next updates" })).toHaveCount(0);
    await page.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByText("No matching notifications.")).toBeVisible();
    await type.selectOption("general");
    await expect(page.getByText("Assembly schedule")).toBeVisible();
    await expect(page.getByText("Friday reminder")).toHaveCount(0);
    await page.getByRole("button", { name: "Archived", exact: true }).click();
    await expect(page.getByText("No matching notifications.")).toBeVisible();
    await type.selectOption("homework");
    await expect(page.getByText("Last term")).toBeVisible();
    await expect(page.getByText("Assembly schedule")).toHaveCount(0);
    await to.fill("2026-12-09");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByText("To date must be on or after From date.")).toBeVisible();
    await to.fill("2026-12-10");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByText("No matching notifications.")).toBeVisible();
    await page.getByRole("button", { name: "Clear search and dates" }).click();
    await expect(from).toHaveValue("");
    await expect(to).toHaveValue("");
    await expect(search).toHaveValue("");
    await type.selectOption("all");
    const archivedResults = page.getByText(/^(Last term|Archived reminder)$/);
    await expect(archivedResults).toHaveText(["Last term", "Archived reminder"]);
    await sort.selectOption("newest");
    await expect(archivedResults).toHaveText(["Archived reminder", "Last term"]);
    await search.fill("assembly");
    const today = page.getByRole("button", { name: "Today", exact: true });
    await today.click();
    await expect(today).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("Last term")).toBeVisible();
    await page.getByRole("button", { name: "All", exact: true }).click();
    await expect(page.getByText("Friday reminder")).toBeVisible();
    await expect(page.getByText("Assembly schedule")).toHaveCount(0);
    await page.getByRole("button", { name: "Unread", exact: true }).click();
    await expect(page.getByText("No matching notifications.")).toBeVisible();
    await page.getByRole("button", { name: "Last 7 days", exact: true }).click();
    await expect(page.getByText("Assembly schedule")).toBeVisible();
    await expect(page.getByText("School calendar")).toHaveCount(0);
    await page.getByRole("button", { name: "Last 30 days", exact: true }).click();
    const unreadResults = page.getByText(/^(Assembly schedule|School calendar)$/);
    await expect(unreadResults).toHaveText(["Assembly schedule", "School calendar"]);
    await sort.selectOption("oldest");
    await expect(unreadResults).toHaveText(["School calendar", "Assembly schedule"]);
    await from.fill("2026-12-10");
    await to.fill("2026-12-10");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByRole("button", { name: "Last 30 days", exact: true })).toHaveAttribute("aria-pressed", "false");
    await expect(page.getByText("Assembly schedule")).toBeVisible();
    await expect(page.getByText("School calendar")).toHaveCount(0);
    await type.selectOption("general");
    await expect(page.getByText("Assembly schedule")).toBeVisible();
    await page.reload();
    await expect(search).toHaveValue("assembly");
    await expect(from).toHaveValue("2026-12-10");
    await expect(to).toHaveValue("2026-12-10");
    await expect(type).toHaveValue("general");
    await expect(sort).toHaveValue("oldest");
    await expect(page.getByRole("button", { name: "Unread", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("Assembly schedule")).toBeVisible();
    await expect(page.getByText("School calendar")).toHaveCount(0);
    await page.getByRole("checkbox", { name: "Select Assembly schedule" }).check();
    await search.fill("unsubmitted");
    await to.fill("2026-12-09");
    await page.getByRole("button", { name: "Search", exact: true }).click();
    await expect(page.getByText("To date must be on or after From date.")).toBeVisible();
    const clearAll = page.getByRole("button", { name: "Clear all filters", exact: true });
    const all = page.getByRole("button", { name: "All", exact: true });
    await clearAll.click();
    await expect(search).toHaveValue("");
    await expect(from).toHaveValue("");
    await expect(to).toHaveValue("");
    await expect(type).toHaveValue("all");
    await expect(sort).toHaveValue("newest");
    await expect(all).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("To date must be on or after From date.")).toHaveCount(0);
    await expect(assemblyResults).toHaveText(["Friday reminder", "Assembly schedule"]);
    await expect(page.getByRole("checkbox", { name: "Select Assembly schedule" })).not.toBeChecked();

    await page.getByRole("button", { name: "Archived", exact: true }).click();
    await type.selectOption("homework");
    await today.click();
    await expect(today).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByText("Last term")).toBeVisible();
    await page.reload();
    await expect(today).toHaveAttribute("aria-pressed", "true");
    await expect(page.getByRole("button", { name: "Archived", exact: true })).toHaveAttribute("aria-pressed", "true");
    await expect(type).toHaveValue("homework");
    await expect(page.getByText("Last term")).toBeVisible();
    await clearAll.click();
    await expect(today).toHaveAttribute("aria-pressed", "false");
    await expect(all).toHaveAttribute("aria-pressed", "true");
    await expect(type).toHaveValue("all");
    await expect(page.getByText("Last term")).toHaveCount(0);
    await expect(assemblyResults).toHaveText(["Friday reminder", "Assembly schedule"]);
    await page.reload();
    await expect(today).toHaveAttribute("aria-pressed", "false");
    await expect(all).toHaveAttribute("aria-pressed", "true");
    await expect(type).toHaveValue("all");
    await expect(sort).toHaveValue("newest");
    await expect(search).toHaveValue("");
    await expect(assemblyResults).toHaveText(["Friday reminder", "Assembly schedule"]);
    await expect(page.getByText("2 unread notifications", { exact: true })).toBeVisible();
  });
}

for (const role of ["student", "parent"] as const) {
  test(`${role} loads account filters after sign-in on a fresh device and resets them`, async ({ browser }) => {
    let saved: string | null = null;
    const origin = role === "parent" ? "http://localhost:5193/family" : "http://localhost:5194/";
    const openDevice = async () => {
      const context = await browser.newContext({ serviceWorkers: "block" });
      await context.route("**/api/v1/**", (route) => {
        const path = new URL(route.request().url()).pathname;
        if (path.endsWith("/dev/role-login/")) {
          expect(route.request().postDataJSON()).toEqual({ role });
          return route.fulfill({ json: { access: role, refresh: "demo-refresh" } });
        }
        expect(route.request().headers().authorization).toBe(`Bearer ${role}`);
        if (path.endsWith("/notify/inbox/preferences/")) {
          if (route.request().method() === "POST") saved = route.request().postDataJSON().query;
          return route.fulfill({ json: { query: saved } });
        }
        if (path.endsWith("/children/")) return route.fulfill({ json: [student] });
        if (path.endsWith("/dashboard/")) return route.fulfill({ json: {
          balance: 0, attendance: {}, notices: [], exams: [],
        } });
        if (path.endsWith("/notify/inbox/unread-count/")) return route.fulfill({ json: { unread_count: 0 } });
        if (path.endsWith("/notify/inbox/")) return route.fulfill({ json: { results: [] } });
        return route.fulfill({ status: 404, json: {} });
      });
      return context.newPage();
    };
    const enter = async (device: Page) => {
      await device.getByRole("combobox", { name: "Demo role", exact: true }).selectOption(role);
      await device.getByRole("button", { name: "Enter demo" }).click();
    };

    const first = await openDevice();
    let second: Page | undefined;
    try {
      await first.goto(origin);
      await enter(first);
      await first.getByRole("combobox", { name: "Sort school updates" }).selectOption("oldest");
      await first.getByRole("combobox", { name: "Notification type" }).selectOption("homework");
      await first.getByRole("button", { name: "Archived", exact: true }).click();
      await first.getByRole("searchbox", { name: "Search school updates" }).fill("assembly");
      await first.getByRole("button", { name: "Last 7 days", exact: true }).click();
      await expect.poll(() => saved).toBe("filter=archived&sort=oldest&type=homework&search=assembly&period=last_7_days");

      await first.getByRole("button", { name: "Switch role" }).click();
      await enter(first);
      await expect(first.getByRole("searchbox")).toHaveValue("assembly");
      second = await openDevice();
      await second.goto(origin);
      await enter(second);
      await expect(second.getByRole("searchbox")).toHaveValue("assembly");
      await expect(second.getByRole("combobox", { name: "Sort school updates" })).toHaveValue("oldest");
      await expect(second.getByRole("combobox", { name: "Notification type" })).toHaveValue("homework");
      await expect(second.getByRole("button", { name: "Archived", exact: true })).toHaveAttribute("aria-pressed", "true");
      await expect(second.getByRole("button", { name: "Last 7 days", exact: true })).toHaveAttribute("aria-pressed", "true");

      await second.getByRole("button", { name: "Clear all filters" }).click();
      await expect.poll(() => saved).toBe("");
      await first.reload();
      await expect(first.getByRole("searchbox")).toHaveValue("");
      await expect(first.getByRole("button", { name: "All", exact: true })).toHaveAttribute("aria-pressed", "true");
      await expect(first.getByRole("combobox", { name: "Sort school updates" })).toHaveValue("newest");
    } finally {
      await first.context().close();
      await second?.context().close();
    }
  });
}
