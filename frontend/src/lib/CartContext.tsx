import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "./api";
import { useAuth } from "./AuthContext";
import type { Cart } from "./types";

interface CartValue {
  cart: Cart | null;
  count: number;
  refresh: () => Promise<void>;
  setCart: (c: Cart | null) => void;
}

const CartContext = createContext<CartValue | null>(null);

export function CartProvider({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  const [cart, setCart] = useState<Cart | null>(null);

  const refresh = useCallback(async () => {
    if (!user) {
      setCart(null);
      return;
    }
    try {
      setCart(await api.cart());
    } catch {
      /* the badge is non-critical */
    }
  }, [user]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const count = cart ? cart.items.reduce((n, l) => n + l.qty, 0) : 0;
  const value = useMemo(() => ({ cart, count, refresh, setCart }), [cart, count, refresh]);
  return <CartContext.Provider value={value}>{children}</CartContext.Provider>;
}

export function useCart(): CartValue {
  const ctx = useContext(CartContext);
  if (!ctx) throw new Error("useCart outside CartProvider");
  return ctx;
}
