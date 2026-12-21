import { useEffect, useRef, useState } from "react";
import { formatRemaining } from "../lib/format";
import { useServerClock } from "../lib/clock";

interface Props {
  endAt: string | null | undefined;
  /** Called once when the countdown reaches zero. */
  onEnd?: () => void;
  className?: string;
  /** Announce the final minutes to screen readers. */
  announce?: boolean;
  /** Text shown instead of "Ended" when time is up. */
  endedLabel?: string;
}

export const URGENT_MS = 2 * 60 * 1000;

export function Countdown({ endAt, onEnd, className = "", announce = false, endedLabel }: Props) {
  const { now } = useServerClock();
  const end = endAt ? new Date(endAt).getTime() : NaN;
  const [, setTick] = useState(0);
  const firedFor = useRef<number | null>(null);
  const onEndRef = useRef(onEnd);
  onEndRef.current = onEnd;

  useEffect(() => {
    const id = window.setInterval(() => setTick((t) => t + 1), 1000);
    return () => window.clearInterval(id);
  }, []);

  const remaining = end - now();
  const valid = !Number.isNaN(end);

  useEffect(() => {
    if (valid && remaining <= 0 && firedFor.current !== end) {
      firedFor.current = end;
      onEndRef.current?.();
    }
  });

  if (!valid) return <span className={className}>—</span>;

  const urgent = remaining > 0 && remaining <= URGENT_MS;
  const text = remaining <= 0 && endedLabel ? endedLabel : formatRemaining(remaining);
  const secs = Math.ceil(remaining / 1000);
  const spoken = [120, 60, 30, 10, 5].includes(secs) ? `${formatRemaining(remaining)} left` : "";
  return (
    <span className={`countdown ${urgent ? "urgent" : ""} ${className}`} data-testid="countdown">
      {text}
      {announce && (
        <span className="sr-only" aria-live="assertive" role="status">
          {spoken}
        </span>
      )}
    </span>
  );
}
