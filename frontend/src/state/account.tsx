import {
  createContext,
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { account, AccountError, type Session } from "../api/account";

const channel =
  typeof BroadcastChannel === "undefined"
    ? null
    : new BroadcastChannel("career-account");

/** The server ends an unused session after the same time. */
const IDLE = 30 * 60 * 1000;
/** Typing here doesn't reach the server, so tell it now and then that the student is still there. */
const CONTACT = 5 * 60 * 1000;

/** How a session ended without a sign-out: while the student was working, or after they left. */
export type Ended = "active" | "idle" | null;

export const AccountContext = createContext<{
  session: Session | null;
  /** "unknown" means the server didn't answer, so nobody can say whether the student is signed in. */
  status: "loading" | "ready" | "unknown";
  ended: Ended;
  refresh: () => Promise<void>;
}>({ session: null, status: "loading", ended: null, refresh: async () => {} });

const read = () =>
  account<Session | null>("session", null).catch((e) => {
    if (e instanceof AccountError && e.status === 401) return null;
    throw e;
  });

export function AccountProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "unknown">("loading");
  const [ended, setEnded] = useState<Ended>(null);
  const latest = useRef(0);
  const seen = useRef(Date.now());
  const contact = useRef(Date.now());

  function arrive(next: Session) {
    seen.current = contact.current = Date.now();
    setEnded(null);
    setSession(next);
  }
  async function refresh() {
    const request = ++latest.current;
    setStatus((now) => (now === "unknown" ? "loading" : now));
    try {
      const next = await read();
      if (request !== latest.current) return;
      if (next) arrive(next);
      else window.dispatchEvent(new Event("private-expired"));
      setStatus("ready");
    } catch (e) {
      if (request !== latest.current) return;
      setStatus("unknown");
      throw e;
    }
  }
  useEffect(() => {
    void refresh().catch(() => {});
  }, []);
  useEffect(() => {
    if (!channel) return;
    channel.onmessage = ({ data }) => {
      // The student is busy in another tab, so they aren't away from this one.
      if (data === "here") seen.current = Date.now();
      // Signing in elsewhere must not cost this tab its work.
      else if (data === "in") void refresh().catch(() => {});
      // Signing out ends the account here too. A reload leaves none of its data behind.
      else location.reload();
    };
    return () => {
      channel.onmessage = null;
    };
  }, []);

  useEffect(() => {
    // After a session ends mid-work its data can still be on screen, so keep watching for absence.
    if (!session && ended !== "active") return;
    let stopped = false;
    let asking = false;
    let told = 0;
    const away = () => Date.now() - seen.current >= IDLE;
    const end = () => {
      setSession(null);
      setEnded(away() ? "idle" : "active");
    };
    async function check() {
      if (asking) return;
      asking = true;
      const next = await read().catch(() => session);
      asking = false;
      if (stopped) return;
      if (!next) end();
      else if (next.username !== session?.username) arrive(next);
      else contact.current = Date.now();
    }
    const active = () => {
      // Coming back after the limit, before the timer noticed.
      if (away()) return end();
      const now = (seen.current = Date.now());
      if (now - told > 10_000) {
        told = now;
        channel?.postMessage("here");
      }
      if (session && now - contact.current > CONTACT) void check();
    };
    // An absent student isn't checked with the server, because asking would keep the session open.
    const timer = window.setInterval(() => {
      if (away()) end();
      else if (session && Date.now() >= session.expires * 1000) void check();
    }, 10_000);
    const answered = () => {
      contact.current = Date.now();
    };
    const inputs = ["keydown", "pointerdown", "pointermove", "wheel"] as const;
    for (const name of inputs) window.addEventListener(name, active, { passive: true });
    window.addEventListener("private-activity", answered);
    window.addEventListener("private-expired", end);
    return () => {
      stopped = true;
      clearInterval(timer);
      for (const name of inputs) window.removeEventListener(name, active);
      window.removeEventListener("private-activity", answered);
      window.removeEventListener("private-expired", end);
    };
  }, [session, ended]);
  return (
    <AccountContext.Provider value={{ session, status, ended, refresh }}>
      {children}
    </AccountContext.Provider>
  );
}

export function notifyTabs(change: "in" | "out") {
  channel?.postMessage(change);
}
