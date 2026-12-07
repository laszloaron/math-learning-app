import { useCallback, useEffect, useRef } from "react";

export interface Debounced<A extends unknown[]> {
  /** Schedule the call; a later `run` replaces it. */
  run(...args: A): void;
  /** Run the pending call now, if there is one. */
  flush(): void;
  /** Drop the pending call. */
  cancel(): void;
}

/**
 * `callback` runs `ms` after the last call. The latest callback is used. On unmount a pending
 * call is dropped, or run with `flushOnUnmount` (e.g. answers that must not be lost).
 */
export function useDebouncedCallback<A extends unknown[]>(
  callback: (...args: A) => void,
  ms: number,
  { flushOnUnmount = false }: { flushOnUnmount?: boolean } = {},
): Debounced<A> {
  const saved = useRef(callback);
  const timer = useRef<number | null>(null);
  const pending = useRef<A | null>(null);
  useEffect(() => {
    saved.current = callback;
  }, [callback]);

  const cancel = useCallback(() => {
    if (timer.current !== null) window.clearTimeout(timer.current);
    timer.current = null;
    pending.current = null;
  }, []);
  const flush = useCallback(() => {
    const args = pending.current;
    cancel();
    if (args) saved.current(...args);
  }, [cancel]);
  const run = useCallback(
    (...args: A) => {
      pending.current = args;
      if (timer.current !== null) window.clearTimeout(timer.current);
      timer.current = window.setTimeout(flush, ms);
    },
    [flush, ms],
  );
  useEffect(() => (flushOnUnmount ? flush : cancel), [flushOnUnmount, flush, cancel]);

  return { run, flush, cancel };
}
