import { useCallback, useEffect, useRef, useState } from "react";
import { BadLink } from "../api/careers";

export interface Remote<T> {
  data?: T;
  error?: string;
  loading: boolean;
  /** Missing when asking again can’t help. */
  retry?: () => void;
}

const describe = (error: unknown) => {
  if (error instanceof DOMException && error.name === "TimeoutError")
    return "This is taking too long. Try again in a moment.";
  if (error instanceof TypeError)
    return "The service can’t be reached. Check that it is running, then try again.";
  return error instanceof Error && error.message
    ? error.message
    : "Something went wrong. Try again.";
};

/** Load data for a key, cancel it when the key changes, and keep one retry path.
 *  A null key waits. With `keep`, the previous answer stays on screen while a new one loads. */
export function useRemote<T>(
  key: string | null,
  load: (signal: AbortSignal) => Promise<T>,
  keep = false,
): Remote<T> {
  const [state, setState] = useState<{
    key: string | null;
    data?: T;
    error?: string;
    final?: boolean;
  }>({ key: null });
  const [attempt, setAttempt] = useState(0);
  const latest = useRef(load);
  latest.current = load;
  useEffect(() => {
    if (key === null) return;
    const controller = new AbortController();
    latest
      .current(controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) setState({ key, data });
      })
      .catch((error: unknown) => {
        if (!controller.signal.aborted) 
          setState({ key, error: describe(error), final: error instanceof BadLink });
      });
    return () => controller.abort();
  }, [key, attempt]);
  const retry = useCallback(() => {
    setState({ key: null });
    setAttempt((n) => n + 1);
  }, []);
  const current = state.key === key;
  return {
    data: current || keep ? state.data : undefined,
    error: current ? state.error : undefined,
    loading: key !== null && !current,
    retry: current && state.final ? undefined : retry,
  };
}
