import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import { useAuth } from "./AuthContext";

interface WatchValue {
  /** True if the signed-in user is watching this listing. */
  has: (id: number) => boolean;
  /** Add or remove from the watchlist. Resolves to the new state; throws on failure. */
  toggle: (id: number) => Promise<boolean>;
}

const WatchContext = createContext<WatchValue | null>(null);

/** One shared set of watched ids, so every card on a page shows the right state without refetching. */
export function WatchProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [ids, setIds] = useState<Set<number>>(new Set());

  useEffect(() => {
    if (!user) {
      setIds(new Set());
      return;
    }
    let alive = true;
    api.watchlist().then((list) => alive && setIds(new Set(list.map((c) => c.id)))).catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [user]);

  const has = useCallback((id: number) => ids.has(id), [ids]);
  const toggle = useCallback(
    async (id: number) => {
      const on = ids.has(id);
      if (on) await api.unwatch(id);
      else await api.watch(id);
      setIds((cur) => {
        const next = new Set(cur);
        if (on) next.delete(id);
        else next.add(id);
        return next;
      });
      return !on;
    },
    [ids],
  );

  const value = useMemo(() => ({ has, toggle }), [has, toggle]);
  return <WatchContext.Provider value={value}>{children}</WatchContext.Provider>;
}

export function useWatch(): WatchValue {
  const ctx = useContext(WatchContext);
  if (!ctx) throw new Error("useWatch outside WatchProvider");
  return ctx;
}
