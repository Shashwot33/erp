export type Tokens = { access: string; refresh: string };
export type Session = Tokens & { tenant: string };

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
): Promise<T> {
  const headers = new Headers({ "Accept-Language": language, Accept: "application/json" });
  if (tenant) headers.set("X-Tenant", tenant);
  if (access) headers.set("Authorization", `Bearer ${access}`);
  if (data !== undefined) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/v1/${path}`, {
    method,
    headers,
    body: data === undefined ? undefined : JSON.stringify(data),
    cache: "no-store",
  });
  if (!response.ok) throw new ApiError(response.status);
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}
