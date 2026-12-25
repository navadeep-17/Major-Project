import { useContext, useEffect, useState } from "react";
import { account, type Dashboard } from "../../api/account";
import { Loading, Problem } from "../../components/Notice";
import { go } from "../../router";
import { AccountContext, notifyTabs } from "../../state/account";
import { useStore } from "../../state/store";
import { Privacy } from "./Privacy";
import { SavedItems } from "./SavedItems";
import { SavedProfile } from "./SavedProfile";
import { SignIn } from "./SignIn";

const message = (e: unknown) =>
  e instanceof TypeError
    ? "The account service can’t be reached. Try again in a moment."
    : e instanceof Error
      ? e.message
      : "Request failed. Try again.";
export type Update = (path: string, body: unknown) => Promise<boolean>;

export function AccountPage() {
  const { session, loading, refresh } = useContext(AccountContext);
  const { load } = useStore();
  const [data, setData] = useState<Dashboard | null>(null);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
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
            setError(message(e));
          }
        });
    return () => {
      current = false;
    };
  }, [session]);
  if (loading)
    return (
      <div className="page">
        <Loading>Checking whether you’re signed in</Loading>
      </div>
    );
  if (!session) return <SignIn />;

  const update: Update = async (path, body) => {
    if (busy) return false;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await account(path, session, body);
      if (
        ["logout", "delete"].includes(path) ||
        (path === "consent" && session.storage)
      ) {
        notifyTabs();
        location.reload();
        return true;
      }
      if (path === "consent") await refresh();
      else setData(await account<Dashboard>("dashboard", session));
      setNotice(path === "feedback" ? "Feedback saved." : "Your account is updated.");
      return true;
    } catch (e) {
      setError(message(e));
      return false;
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="page account">
      <header className="page-head">
        <div className="row spread">
          <h1>{session.username}</h1>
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
      {error && <Problem title="That didn’t work">{error}</Problem>}
      <p role="status" className={busy || notice ? "account-status" : "sr-only"}>
        {busy ? "Updating" : notice}
      </p>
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
              <button type="button" className="button" onClick={() => location.reload()}>
                Reload my account
              </button>
            </div>
          ) : (
            <Loading>Loading what you’ve saved</Loading>
          )
        ) : (
          <>
            <SavedProfile
              profile={data.profile}
              edit={(profile) => {
                load(profile);
                go("profile");
              }}
            />
            <SavedItems items={data.items} update={update} />
          </>
        )}
        <Privacy storage={session.storage} update={update} />
      </fieldset>
    </div>
  );
}
