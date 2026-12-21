import { useSyncExternalStore } from "react";

// offset = serverNow - clientNow (ms). Product payloads carry a precise server_time;
// the HTTP Date header (1 s resolution) is only used until a precise value arrives.
let offset = 0;
let precise = false;
const listeners = new Set<() => void>();

function set(next: number) {
  if (next === offset) return;
  offset = next;
  listeners.forEach((l) => l());
}

export function syncServerTime(serverTimeIso: string): void {
  const t = new Date(serverTimeIso).getTime();
  if (Number.isNaN(t)) return;
  precise = true;
  set(t - Date.now());
}

export function syncFromDateHeader(header: string | null): void {
  if (precise || !header) return;
  const t = new Date(header).getTime();
  if (!Number.isNaN(t)) set(t - Date.now());
}

export function serverNow(): number {
  return Date.now() + offset;
}

function subscribe(l: () => void) {
  listeners.add(l);
  return () => listeners.delete(l);
}

/** Server-aligned "now" helper. */
export function useServerClock(): { offset: number; now: () => number } {
  const o = useSyncExternalStore(subscribe, () => offset);
  return { offset: o, now: () => Date.now() + o };
}
