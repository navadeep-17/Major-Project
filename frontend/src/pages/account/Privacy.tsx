import { Disclosure } from "../../components/Disclosure";
import type { Update } from "./AccountPage";

export function Privacy({ storage, update }: { storage: boolean; update: Update }) {
  return (
    <section aria-label="Privacy">
      <Disclosure title="Privacy and deletion" className="privacy">
        {storage && (
          <div className="row">
            <button
              type="button"
              className="button"
              onClick={() => {
                if (confirm("Withdraw your consent for evaluation and delete all your feedback?"))
                  void update("feedback/withdraw", {});
              }}
            >
              Withdraw and delete feedback
            </button>
            <button
              type="button"
              className="button"
              onClick={() => {
                if (
                  confirm(
                    "Delete your saved profile, matches, bookmarks, plans, progress and feedback? You can still sign in.",
                  )
                )
                  void update("consent", { enabled: false });
              }}
            >
              Turn off saving and delete my data
            </button>
          </div>
        )}
        <form
          className="stack delete-account"
          onSubmit={(e) => {
            e.preventDefault();
            const form = e.currentTarget;
            const password = new FormData(form).get("password");
            form.reset();
            if (confirm("Permanently delete your account and everything in it?"))
              void update("delete", { password });
          }}
        >
          <label className="field">
            Enter your passphrase to delete the account
            <input required type="password" name="password" autoComplete="current-password" />
          </label>
          <div className="row">
            <button className="button danger">Delete account and data</button>
          </div>
        </form>
      </Disclosure>
    </section>
  );
}
