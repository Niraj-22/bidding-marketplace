import { useCallback, useEffect, useState } from "react";
import { api } from "./api";
import { useAuth } from "./AuthContext";

/** Unread notification count for the header bell: checked on load, on focus, and every 30 seconds. */
export function useUnread(): { unread: number; refresh: () => void } {
  const { user } = useAuth();
  const [unread, setUnread] = useState(0);
  const refresh = useCallback(() => {
    if (!user) return setUnread(0);
    api.unreadCount().then((r) => setUnread(r.unread)).catch(() => undefined);
  }, [user]);
  useEffect(() => {
    refresh();
    if (!user) return;
    const t = window.setInterval(refresh, 30_000);
    window.addEventListener("focus", refresh);
    return () => {
      window.clearInterval(t);
      window.removeEventListener("focus", refresh);
    };
  }, [user, refresh]);
  return { unread, refresh };
}
