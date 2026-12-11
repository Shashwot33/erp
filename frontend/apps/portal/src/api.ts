import Dexie, { type EntityTable } from "dexie";

type Cached = { key: string; session: string; value: unknown; expires: number };
const cache = new Dexie("shikshaos-portal") as Dexie & { snapshots: EntityTable<Cached, "key"> };
cache.version(1).stores({ snapshots: "key,session,expires" });

export type Tokens = { access: string; refresh: string };
export type Account = Tokens & { tenant: string; namespace: string; demoRole?: "parent" | "student" };

export class ApiError extends Error {
  constructor(readonly status: number) {
    super(`HTTP ${status}`);
  }
}

export async function rpc<T>(
  path: string, tenant: string, access?: string, payload?: unknown,
): Promise<T> {
  const headers = new Headers({ "Accept-Language": document.documentElement.lang });
  if (tenant) headers.set("X-Tenant", tenant);
  if (access) headers.set("Authorization", `Bearer ${access}`);
  const isForm = payload instanceof FormData;
  if (payload !== undefined && !isForm) headers.set("Content-Type", "application/json");
  const response = await fetch(`/api/v1/${path}`, {
    method: payload === undefined ? "GET" : "POST",
    headers, cache: "no-store",
    body: payload === undefined ? undefined : isForm ? payload : JSON.stringify(payload),
  });
  if (!response.ok) throw new ApiError(response.status);
  const body = await response.text();
  return (body ? JSON.parse(body) : undefined) as T;
}

export async function cachedRead<T>(
  session: string, path: string, load: () => Promise<T>,
): Promise<{ data: T; offline: boolean }> {
  const id = `${session}:${path}`;
  try {
    const data = await load();
    try {
      await cache.snapshots.where("expires").below(Date.now()).delete();
      await cache.snapshots.put({ key: id, session, value: data, expires: Date.now() + 3600000 });
    } catch {
      // Storage can be unavailable in private browsing.
    }
    return { data, offline: false };
  } catch (error) {
    if (error instanceof ApiError) {
      if (error.status === 401 || error.status === 403 || error.status === 404) {
        await cache.snapshots.delete(id).catch(() => undefined);
      }
      throw error;
    }
    const saved = await cache.snapshots.get(id).catch(() => undefined);
    if (saved && saved.expires > Date.now()) return { data: saved.value as T, offline: true };
    throw error;
  }
}

export function schoolUpdatesStorageKey(namespace: string): string {
  return `sansar-school-updates:${namespace}`;
}

export async function clearCache(namespace: string): Promise<void> {
  try {
    sessionStorage.removeItem(schoolUpdatesStorageKey(namespace));
  } catch {
    // Session storage can be unavailable.
  }
  await cache.snapshots.where("session").equals(namespace).delete().catch(() => undefined);
}
