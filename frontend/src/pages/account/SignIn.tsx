import { useContext, useState, type FormEvent } from "react";
import { account } from "../../api/account";
import { AccountContext, notifyTabs } from "../../state/account";

export function SignIn() {
  const { refresh } = useContext(AccountContext);
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    setPending(true);
    setError("");
    try {
      await account(register ? "register" : "login", null, {
        username: data.get("username"),
        password: data.get("password"),
      });
      form.reset();
      notifyTabs();
      await refresh();
    } catch (issue) {
      setError(
        issue instanceof TypeError
          ? "The account service can’t be reached. You can keep exploring without signing in."
          : issue instanceof Error
            ? issue.message
            : "Request failed. Try again.",
      );
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="page account narrow">
      <header className="page-head">
        <h1>{register ? "Create an account" : "Sign in"}</h1>
        <p>
          An account lets you save your profile, matches and learning progress. Everything else
          works without one.
        </p>
      </header>
      <form className="panel stack" onSubmit={submit} key={String(register)}>
        <label className="field">
          Username
          <input
            name="username"
            autoComplete="username"
            required
            pattern="[a-zA-Z0-9_\-]{3,40}"
            minLength={3}
            maxLength={40}
          />
          {register && <small>3 to 40 letters, numbers, hyphens or underscores. Not your email.</small>}
        </label>
        <label className="field">
          Passphrase
          <input
            type="password"
            name="password"
            required
            autoComplete={register ? "new-password" : "current-password"}
            minLength={15}
            maxLength={128}
          />
          <small>15 to 128 characters. It can’t be recovered if you forget it.</small>
        </label>
        {register && (
          <p className="quiet">
            Creating an account stores your username, a protected hash of your passphrase and a
            session. Saving profile data is a separate choice you make afterwards.
          </p>
        )}
        {error && (
          <p role="alert" className="notice error">
            {error}
          </p>
        )}
        <div className="row">
          <button className="button primary" disabled={pending}>
            {register ? "Create account" : "Sign in"}
          </button>
          <button
            className="link-button"
            type="button"
            onClick={() => {
              setRegister(!register);
              setError("");
            }}
          >
            {register ? "I already have an account" : "Create a student account"}
          </button>
        </div>
      </form>
    </div>
  );
}
