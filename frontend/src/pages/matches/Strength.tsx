import type { Matches } from "../../api/matches";
import type { StudentProfile } from "../../api/types";
import { count, listNames, nameKey, shortName } from "../../lib/text";

const headings = {
  none: "We couldn’t match any of your skills yet",
  sparse: "This is a rough first look",
  limited: "A little more would sharpen this list",
  good: "",
};

/** Plain words for how much the profile gave us to work with. */
export function StrengthNotice({ data }: { data: Matches }) {
  const { level, recognized, suggestions } = data.profile_strength;
  if (level === "good") return null;
  return (
    <section className="notice tip strength" aria-labelledby="strength-title">
      <h2 id="strength-title">{headings[level] ?? "Add more to your profile"}</h2>
      {level !== "none" && (
        <p>
          These matches use {count(recognized, "skill")}. That’s enough to start exploring, but many
          careers look alike from here.
        </p>
      )}
      <ul className="bullets">
        {suggestions.map((tip) => (
          <li key={tip}>{tip}</li>
        ))}
      </ul>
      <div className="row">
        <a className="button small" href="#profile">
          Add to my profile
        </a>
        {level === "none" && (
          <a className="button small" href="#career">
            Browse careers
          </a>
        )}
      </div>
    </section>
  );
}

/** Say what was left out of matching and why, so nothing disappears silently. */
export function LeftOut({ data, profile }: { data: Matches; profile: StudentProfile }) {
  const status = new Map(profile.skills.map((s) => [nameKey(s.name), s.possession]));
  const names = (test: (possession?: string) => boolean) =>
    data.excluded.filter((name) => test(status.get(nameKey(name)))).map(shortName);
  const unmatched = names((p) => p === "has_skill");
  const answered = names((p) => p === "does_not_have_skill" || p === "unknown");
  const notes = names((p) => p === undefined);
  const parts = [
    unmatched.length &&
      `${listNames(unmatched)} ${unmatched.length === 1 ? "isn’t" : "aren’t"} on the O*NET list we match with.`,
    answered.length &&
      `${listNames(answered)} ${answered.length === 1 ? "was" : "were"} left out because you marked ${answered.length === 1 ? "it" : "them"} not yet or not sure.`,
    notes.length &&
      `Your notes (${notes.join(", ")}) don’t affect the order until you add them under “Study, interests and goals”.`,
  ].filter(Boolean);
  if (!parts.length) return null;
  return <p className="quiet left-out">{parts.join(" ")}</p>;
}
