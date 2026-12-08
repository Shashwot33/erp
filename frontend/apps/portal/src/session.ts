import { useCallback, useRef, useState } from "react";

import { ApiError, clearCache, rpc, type Account, type Tokens } from "./api";

export function useSession() {
  const [account, setAccount] = useState<Account | null>(null);
  const current = useRef<Account | null>(null);
  const pending = useRef<Promise<Account> | null>(null);

  const update = useCallback((value: Account | null) => {
    const old = current.current;
    current.current = value;
    setAccount(value);
    if (old && old.namespace !== value?.namespace) void clearCache(old.namespace);
  }, []);

  const request = useCallback(async <T,>(path: string, data?: unknown): Promise<T> => {
    const active = current.current;
    if (!active) throw new ApiError(401);
    try {
      return await rpc<T>(path, active.tenant, active.access, data);
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401) throw error;
    }
    if (current.current === active) {
      pending.current ??= rpc<Tokens>("auth/refresh/", active.tenant, undefined, { refresh: active.refresh })
        .then((tokens) => {
          if (current.current !== active) throw new ApiError(401);
          const next = { ...active, ...tokens };
          update(next);
          return next;
        })
        .catch((error) => {
          if (current.current === active && error instanceof ApiError) update(null);
          throw error;
        })
        .finally(() => { pending.current = null; });
      await pending.current;
    }
    const next = current.current;
    if (!next || next.namespace !== active.namespace) throw new ApiError(401);
    return rpc<T>(path, next.tenant, next.access, data);
  }, [update]);

  return { account, update, request };
}

export type RequestApi = ReturnType<typeof useSession>["request"];
