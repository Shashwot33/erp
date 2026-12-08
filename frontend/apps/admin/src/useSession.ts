import { useCallback, useRef, useState } from "react";

import { api, apiBlob, ApiError, type Session, type Tokens } from "./api";

export function useSession() {
  const [session, setSession] = useState<Session | null>(null);
  const current = useRef<Session | null>(null);
  const refreshing = useRef<Promise<Session> | null>(null);

  const update = useCallback((value: Session | null) => {
    current.current = value;
    setSession(value);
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
            const next = { ...tokens, tenant: active.tenant };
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
            const next = { ...tokens, tenant: active.tenant };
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
