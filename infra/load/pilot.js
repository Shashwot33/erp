import { check } from "k6";
import execution from "k6/execution";
import http from "k6/http";

const fixture = JSON.parse(__ENV.PILOT_FIXTURE);
const base = __ENV.PILOT_BASE_URL;
const run = __ENV.PILOT_RUN;
if (!base || !run || fixture.tenant !== "pilot-load") {
  throw new Error("Provide the disposable pilot fixture, base URL, and unique run ID.");
}

export const options = {
  scenarios: {
    fees: { executor: "constant-arrival-rate", exec: "fees", rate: 5, timeUnit: "1s", duration: "10s", preAllocatedVUs: 3 },
    attendance: { executor: "constant-arrival-rate", exec: "attendance", rate: 5, timeUnit: "1s", duration: "10s", preAllocatedVUs: 3 },
  },
  thresholds: {
    checks: ["rate==1"],
    dropped_iterations: ["count==0"],
    http_req_failed: ["rate==0"],
    "http_req_duration{workflow:fees}": ["p(95)<1000"],
    "http_req_duration{workflow:attendance}": ["p(95)<1000"],
  },
};

function post(path, body, workflow, idempotencyKey) {
  const headers = {
    Authorization: `Bearer ${fixture.token}`,
    "Content-Type": "application/json",
    "X-Tenant": fixture.tenant,
  };
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
  return http.post(`${base}/api/v1/${path}`, JSON.stringify(body), { headers, tags: { workflow } });
}

export function fees() {
  const key = `k6-${run}-${execution.scenario.iterationInTest}`;
  const body = {
    customer_id: fixture.customer,
    method_id: fixture.method,
    amount: 100,
    allocations: [{ invoice_id: fixture.invoice, amount: 100 }],
  };
  const result = post("finance/payments/", body, "fees", key);
  if (!check(result, { "payment accepted": (r) => r.status === 201 })) return;
  const replay = post("finance/payments/", body, "fees", key);
  check(replay, { "payment replay preserves ID": (r) => r.status === 201 && r.json("id") === result.json("id") });
}

export function attendance() {
  const result = post("school/attendance/mark/", {
    year_id: fixture.year,
    section_id: fixture.section,
    day: fixture.day,
    period: "load",
    marks: [{ enrollment_id: fixture.enrollment, status: "present" }],
  }, "attendance");
  check(result, { "attendance accepted": (r) => r.status === 200 && r.json("count") === 1 });
}
