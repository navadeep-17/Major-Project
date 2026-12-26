import { useContext } from "react";
import { AccountContext } from "../state/account";
import { useStore } from "../state/store";

/** Say that the account was closed, and what happened to the student's answers. */
export function SessionEnded() {
  const { ended } = useContext(AccountContext);
  const { empty, hidden } = useStore();
  if (!ended) return null;
  return (
    <div role="alert" className="notice tip session-ended">
      <p>
        <strong>You were signed out{ended === "idle" && " because you were away for a while"}.</strong>{" "}
        {hidden
          ? "We hid your answers to keep them private. Sign in again to get them back."
          : empty
            ? "Sign in again to see what you saved."
            : "Your answers are still here. Sign in again to save them."}{" "}
        <a href="#dashboard">Sign in</a>
      </p>
    </div>
  );
}
