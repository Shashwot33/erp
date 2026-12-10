import { demoRoles } from "@sansar/ui";
import { useCallback, useRef, useState } from "react";

import { api, apiBlob, ApiError, type Session, type Tokens } from "./api";

const sessionKey = "sansar-admin-session";

function restoreSession(allowDemoSessions: boolean): Session | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(sessionKey) ?? "null") as Session | null;
    if (saved && typeof saved.tenant === "string" && typeof saved.access === "string" && typeof saved.refresh === "string") {
      const role: unknown = saved.demoRole;
      const staffRole = demoRoles.some(
        (candidate) => candidate !== "parent" && candidate !== "student" && candidate !== "pilot" && candidate === role,
      );
      if (role === undefined || (allowDemoSessions && staffRole)) return saved;
    }
  } catch {
    // Continue without persistence if this browser blocks session storage.
  }
  return null;
}

export function useSession(allowDemoSessions: boolean) {
  const [session, setSession] = useState(() => restoreSession(allowDemoSessions));
  const current = useRef(session);
  const refreshing = useRef<Promise<Session> | null>(null);

  const update = useCallback((value: Session | null) => {
    current.current = value;
    setSession(value);
    try {
      if (value) sessionStorage.setItem(sessionKey, JSON.stringify(value));
      else sessionStorage.removeItem(sessionKey);
    } catch {
      // The in-memory session still works.
    }
  }, []);

  const request = useCallback(async <T,>(path: string, data?: unknown, method?: string, headers?: Record<string, string>): Promise<T> => {
    const active = current.current;
    if (!active) throw new ApiError(401);
    try {
      return await api<T>(path, active.tenant, active.access, data, method, undefined, headers);
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401 || !current.current) throw error;
    }
    if (current.current === active) {
      if (!refreshing.current) {
        refreshing.current = api<Tokens>("auth/refresh/", active.tenant, undefined, { refresh: active.refresh })
          .then((tokens) => {
            const next = { ...active, ...tokens };
            if (current.current !== active) throw new ApiError(401);
            update(next);
            return next;
          })
          .catch((error: unknown) => {
            if (current.current === active) update(null);
            throw error;
          })
          .finally(() => { refreshing.current = null; });
      }
      await refreshing.current;
    }
    const next = current.current;
    if (!next) throw new ApiError(401);
    return api<T>(path, next.tenant, next.access, data, method, undefined, headers);
  }, [update]);

  const download = useCallback(async (path: string, data: unknown, method = "POST"): Promise<Blob> => {
    const active = current.current;
    if (!active) throw new ApiError(401);
    try {
      return await apiBlob(path, active.tenant, active.access, data, method);
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401 || !current.current) throw error;
    }
    if (current.current === active) {
      if (!refreshing.current) {
        refreshing.current = api<Tokens>("auth/refresh/", active.tenant, undefined, { refresh: active.refresh })
          .then((tokens) => {
            const next = { ...active, ...tokens };
            if (current.current !== active) throw new ApiError(401);
            update(next);
            return next;
          })
          .catch((error: unknown) => {
            if (current.current === active) update(null);
            throw error;
          })
          .finally(() => { refreshing.current = null; });
      }
      await refreshing.current;
    }
    const next = current.current;
    if (!next) throw new ApiError(401);
    return apiBlob(path, next.tenant, next.access, data, method);
  }, [update]);

  return { session, update, request, download };
}

export type RequestApi = ReturnType<typeof useSession>["request"];
