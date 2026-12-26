import { useContext, useMemo, useState } from "react";
import { account, accountMessage } from "../api/account";
import { AccountContext } from "../state/account";
import { useStore } from "../state/store";

export function Save({
  path,
  body,
  label,
}: {
  path: string;
  body: unknown;
  label: string;
}) {
  const { session, status, refresh } = useContext(AccountContext);
  const { saved, markSaved } = useStore();
  // Tied to exactly what was sent, so any later change shows as not saved yet.
  const request = useMemo(() => path + JSON.stringify(body), [path, body]);
  const done = saved.has(request);
  const [failed, setFailed] = useState({ request: "", message: "" });
  const [busy, setBusy] = useState(false);
  if (!session && status === "loading") return null;
  if (!session && status === "unknown")
    return (
      <p className="quiet">
        We can’t reach your account right now.{" "}
        <button
          type="button"
          className="link-button"
          onClick={() => void refresh().catch(() => {})}
        >
          Try again
        </button>
      </p>
    );
  if (!session?.storage)
    return (
      <a className="quiet" href="#dashboard">
        {session ? "Turn on saving" : "Sign in"} to {label.toLowerCase()}
      </a>
    );
  async function save() {
    // The button stays in reach of the keyboard, so it isn't disabled. Saving twice would keep
    // two copies.
    if (busy || done) return;
    setBusy(true);
    setFailed({ request: "", message: "" });
    try {
      await account(path, session, body);
      markSaved(request);
    } catch (error) {
      setFailed({ request, message: accountMessage(error) });
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="row save">
      <button type="button" className="button" aria-disabled={busy || done} onClick={save}>
        {busy ? "Saving…" : label}
      </button>
      <span role="status" className="quiet">
        {done ? "Saved to your account." : failed.request === request && failed.message}
      </span>
    </div>
  );
}
