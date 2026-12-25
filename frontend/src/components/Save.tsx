import { useContext, useState } from "react";
import { account } from "../api/account";
import { AccountContext } from "../state/account";

export function Save({
  path,
  body,
  label,
}: {
  path: string;
  body: unknown;
  label: string;
}) {
  const { session } = useContext(AccountContext);
  const [status, setStatus] = useState("");
  const [busy, setBusy] = useState(false);
  if (!session?.storage)
    return (
      <a className="quiet" href="#dashboard">
        {session ? "Turn on saving" : "Sign in"} to {label.toLowerCase()}
      </a>
    );
  async function save() {
    setBusy(true);
    setStatus("");
    try {
      await account(path, session, body);
      setStatus("Saved to your account.");
    } catch (error) {
      setStatus(error instanceof Error ? error.message : "Unable to save.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="row save">
      <button type="button" className="button" disabled={busy} onClick={save}>
        {busy ? "Saving…" : label}
      </button>
      <span role="status" className="quiet">
        {status}
      </span>
    </div>
  );
}
