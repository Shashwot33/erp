export type Tokens = { access: string; refresh: string };
export const staffDemoRoles = ["teacher", "admin", "super_admin", "principal", "coordinator", "accountant", "canteen_vendor", "gate_operator", "nurse", "receptionist"] as const;
export type StaffDemoRole = typeof staffDemoRoles[number];
export type Session = Tokens & { tenant: string; demoRole?: StaffDemoRole };

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`Request failed (${status})`);
  }
}

export async function api<T>(
  path: string,
  tenant: string,
  access?: string,
  data?: unknown,
  method = data === undefined ? "GET" : "POST",
  language = document.documentElement.lang,
  extraHeaders?: Record<string, string>,
): Promise<T> {
  const headers = new Headers({ "Accept-Language": language, Accept: "application/json", ...extraHeaders });
  if (tenant) headers.set("X-Tenant", tenant);
  if (access) headers.set("Authorization", `Bearer ${access}`);
  const isForm = data instanceof FormData;
  if (data !== undefined && !isForm) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/v1/${path}`, {
    method,
    headers,
    body: isForm ? data : data === undefined ? undefined : JSON.stringify(data),
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(response.status);
  const body = await response.text();
  return (body ? JSON.parse(body) : undefined) as T;
}

export async function apiBlob(
  path: string,
  tenant: string,
  access: string,
  data: unknown,
  method = "POST",
  language = document.documentElement.lang,
): Promise<Blob> {
  const headers = new Headers({
    "Accept-Language": language,
    Accept: "text/csv, application/xml, application/json",
    Authorization: `Bearer ${access}`,
    "Content-Type": "application/json",
  });
  if (tenant) headers.set("X-Tenant", tenant);
  const response = await fetch(`/api/v1/${path}`, {
    method,
    headers,
    body: JSON.stringify(data),
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(response.status);
  return response.blob();
}
