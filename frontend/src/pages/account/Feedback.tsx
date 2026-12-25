import type { FormEvent } from "react";
import type { SavedItem } from "../../api/account";
import { Disclosure } from "../../components/Disclosure";
import type { Update } from "./AccountPage";

export function Feedback({ item, update }: { item: SavedItem; update: Update }) {
  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = e.currentTarget;
    const data = new FormData(form);
    if (
      await update("feedback", {
        item: item.id,
        target: data.get("target"),
        rating: Number(data.get("rating")),
        comment: data.get("comment") || null,
        evaluation_consent: data.has("consent"),
      })
    )
      form.reset();
  }
  return (
    <Disclosure title="Tell us if this helped" note="Optional" className="feedback">
      <form onSubmit={submit} className="stack">
        {item.kind === "roadmap" ? (
          <input type="hidden" name="target" value="roadmap" />
        ) : (
          <label className="field">
            What are you rating?
            <select name="target">
              <option value="recommendation">The career match</option>
              <option value="explanation">The source records</option>
            </select>
          </label>
        )}
        <label className="field">
          How helpful was it?
          <select name="rating" required defaultValue="">
            <option value="" disabled>
              Choose from 1 (not at all) to 5 (very)
            </option>
            {[1, 2, 3, 4, 5].map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        <label className="field">
          Comment (optional)
          <textarea name="comment" maxLength={2000} rows={2} placeholder="Leave out anything that identifies you" />
        </label>
        <label className="check">
          <input type="checkbox" name="consent" required />I agree to store this rating and comment
          with the saved item’s method and version for future research and evaluation.
        </label>
        <div className="row">
          <button className="button">Send feedback</button>
        </div>
      </form>
    </Disclosure>
  );
}
