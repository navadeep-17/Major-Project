import { useContext, useEffect, useRef, useState } from "react";
import {
  account,
  AccountError,
  accountMessage,
  type Dashboard,
} from "../../api/account";
import type { StudentProfile } from "../../api/types";
import { Loading, Problem } from "../../components/Notice";
import { go } from "../../router";
import { AccountContext, notifyTabs } from "../../state/account";
import { fromProfile, sameAnswers, toProfile } from "../../state/draft";
import { useStore } from "../../state/store";
import { Privacy } from "./Privacy";
import { SavedItems } from "./SavedItems";
import { SavedProfile } from "./SavedProfile";
import { SignIn } from "./SignIn";

export type Update = (path: string, body: unknown) => Promise<boolean>;

export function AccountPage() {
  const { session, status, refresh } = useContext(AccountContext);
  const { load, profile: current, empty, saved, forgetSaved } = useStore();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const used = useRef<Element | null>(null);
  const title = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    // The server may be back since the last look.
    if (status === "unknown") void refresh().catch(() => {});
    // Once, when the page opens.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
  useEffect(() => {
    let current = true;
    setData(null);
    setError("");
    if (session?.storage)
      account<Dashboard>("dashboard", session)
        .then((value) => {
          if (current) setData(value);
        })
        .catch((e) => {
          if (current) {
            setData(null);
            setError(accountMessage(e));
          }
        });
    return () => {
      current = false;
    };
  }, [session]);
  // Controls are off while a change is saved, which drops keyboard focus. Put it back after.
  useEffect(() => {
    if (busy || !used.current) return;
    const target = used.current;
    used.current = null;
    if (target instanceof HTMLElement && target.isConnected) target.focus({ preventScroll: true });
    else title.current?.focus();
  }, [busy]);
  if (!session && status === "loading")
    return (
      <div className="page">
        <Loading>Checking whether you’re signed in</Loading>
      </div>
    );
  if (!session && status === "unknown")
    return (
      <div className="page">
        <header className="page-head">
          <h1>Account</h1>
        </header>
        <Problem
          title="We can’t reach your account"
          retry={() => void refresh().catch(() => {})}
        >
          We can’t tell if you’re signed in right now. You can still use the other pages.
        </Problem>
      </div>
    );
  if (!session) return <SignIn />;

  const leave = () => {
    notifyTabs("out");
    location.reload();
  };
  const update: Update = async (path, body) => {
    if (busy) return false;
    used.current = document.activeElement;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await account(path, session, body);
      if (
        ["logout", "delete"].includes(path) ||
        (path === "consent" && session.storage)
      ) {
        leave();
        return true;
      }
      if (path === "consent") {
        await refresh();
        notifyTabs("in");
      } else setData(await account<Dashboard>("dashboard", session));
      if (path === "remove") forgetSaved();
      setNotice(path === "feedback" ? "Feedback saved." : "Your account is updated.");
      return true;
    } catch (e) {
      // Signing out of a session that has already ended still means leaving nothing behind.
      if (path === "logout" && e instanceof AccountError && e.status === 401) leave();
      setError(accountMessage(e));
      return false;
    } finally {
      setBusy(false);
    }
  };
  function edit(stored: StudentProfile) {
    const same = sameAnswers(toProfile(fromProfile(stored)), current);
    const unsaved = !empty && !same && !saved.has("profile" + JSON.stringify(current));
    if (
      unsaved &&
      !confirm("Your profile page has answers you haven’t saved. Replace them with your saved profile?")
    )
      return;
    load(stored);
    go("profile");
  }
  return (
    <div className="page account">
      <header className="page-head">
        <div className="row spread">
          <h1 ref={title} tabIndex={-1}>
            {session.username}
          </h1>
          <button
            type="button"
            className="button"
            disabled={busy}
            onClick={() => update("logout", {})}
          >
            Sign out
          </button>
        </div>
      </header>
      {/* Changes happen far down the page, so what came of them stays in view. */}
      <div className="account-messages">
        {error && <Problem title="That didn’t work">{error}</Problem>}
        <p role="status" className={busy || notice ? "account-status" : "sr-only"}>
          {busy ? "Updating" : notice}
        </p>
      </div>
      <fieldset disabled={busy} className="stack stack-lg">
        {!session.storage ? (
          <form
            className="panel stack"
            onSubmit={(e) => {
              e.preventDefault();
              void update("consent", { enabled: true });
            }}
          >
            <h2>Choose what to keep</h2>
            <p>
              Turn on saving to keep your profile, bookmarks, matches with the answers behind them,
              roadmaps and progress in this local database until you remove them. Turning it off
              deletes these records and any feedback on them. Gemini explanations ask for separate
              consent.
            </p>
            <label className="check">
              <input required type="checkbox" name="storage" />I consent to storing the personal data
              I choose to save.
            </label>
            <div className="row">
              <button className="button primary">Turn on saving</button>
            </div>
          </form>
        ) : !data ? (
          error ? (
            <div className="row">
              <button
                type="button"
                className="button"
                onClick={() => void refresh().catch((e) => setError(accountMessage(e)))}
              >
                Reload my account
              </button>
            </div>
          ) : (
            <Loading>Loading what you’ve saved</Loading>
          )
        ) : (
          <>
            <SavedProfile profile={data.profile} edit={edit} />
            <SavedItems items={data.items} update={update} />
          </>
        )}
        <Privacy storage={session.storage} update={update} />
      </fieldset>
    </div>
  );
}
