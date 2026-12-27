import { useState } from "react";
import type { Matches, Question } from "../../api/matches";
import type { StudentProfile } from "../../api/types";
import { Marker } from "../../components/Marker";
import { unusedInRanking } from "../../lib/ranking";
import { count, listNames, nameKey, shortName } from "../../lib/text";
import { MAX_CONTEXTS, MAX_SKILLS } from "../../state/draft";
import { useStore } from "../../state/store";

const headings = {
  none: "We couldn’t match any of your skills yet",
  sparse: "This is a rough first look",
  limited: "A little more would sharpen this list",
  good: "",
};

/** Skills the student has that the ranking left out, by the reason. */
function leftOut(data: Matches, { skills }: StudentProfile) {
  const excluded = new Set(data.excluded.map(nameKey));
  const out = skills.filter((s) => s.possession === "has_skill" && excluded.has(nameKey(s.name)));
  // A listed skill is also left out when a "not yet" kept as a note names the same tool.
  const doubt = skills.some((s) => s.possession !== "has_skill" && !s.canonical_element_id);
  const listed = out.filter((s) => s.canonical_element_id);
  const names = (some: typeof out) => some.map((s) => shortName(s.name));
  return {
    tools: names(listed.filter((s) => unusedInRanking(s) || !doubt)),
    twice: names(listed.filter((s) => !unusedInRanking(s) && doubt)),
    unlisted: names(out.filter((s) => !s.canonical_element_id)),
  };
}

/** Plain words for how much the profile gave us to work with. */
export function StrengthNotice({ data, ranked }: { data: Matches; ranked: StudentProfile }) {
  const { level, recognized, suggestions, questions = [] } = data.profile_strength;
  if (level === "good") return null;
  // Something to tick says more than advice about what to add.
  if (questions.length)
    return (
      <section className="notice tip strength asking" aria-labelledby="strength-title">
        <div>
          <h2 id="strength-title">{headings[level]}</h2>
          <p>
            These matches use {count(recognized, "skill")}. Tick what’s true to sort them better. A
            blank never counts against you.
          </p>
        </div>
        <Questions questions={questions} />
      </section>
    );
  const { tools } = leftOut(data, ranked);
  const only = level === "none" && tools.length > 0;
  return (
    <section className="notice tip strength" aria-labelledby="strength-title">
      <h2 id="strength-title">
        {only
          ? "Add another skill to get matches"
          : (headings[level] ?? "Add more to your profile")}
      </h2>
      {only && (
        <p>
          {listNames(tools)} {tools.length === 1 ? "counts" : "count"} when you compare careers, but{" "}
          {tools.length === 1 ? "it can’t" : "they can’t"} change your matches yet. Add another
          skill you have, such as Writing or Mathematics.
        </p>
      )}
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

/** Asked because the answers would separate the careers now in front. Each starts as a dashed
 *  ring, "you haven't said", and only a tick fills it. */
function Questions({ questions }: { questions: Question[] }) {
  const { answer, draft } = useStore();
  const [rejected, setRejected] = useState(false);
  const capacity = {
    skill: MAX_SKILLS - draft.skills.length,
    activity: MAX_CONTEXTS - draft.contexts.length,
  };
  const [ticked, setTicked] = useState<string[]>([]);
  const groups = [
    ["skill", "Have you used or practised any of these?"],
    ["activity", "Would you enjoy any of these?"],
  ] as const;
  function update() {
    const chosen = questions.filter((q) => ticked.includes(q.key));
    const accepted = answer(
      chosen
        .filter((q) => q.kind === "skill")
        .map((q) => ({
          name: q.name,
          canonical_element_id: q.key,
          possession: "has_skill",
          proficiency: "unknown",
          source: "self_reported",
        })),
      chosen
        .filter((q) => q.kind === "activity")
        .map((q) => ({ role: "activity", key: q.key, name: q.name, confirmed: true })),
    );
    if (!accepted) {
      setRejected(true);
      return;
    }
    // This button is about to go, so the keyboard moves to the page it refreshes.
    document.querySelector<HTMLElement>("main")?.focus({ preventScroll: true });
  }
  return (
    <div className="questions">
      {groups.map(([kind, title]) => {
        const some = questions.filter((q) => q.kind === kind);
        if (!some.length) return null;
        const remaining = capacity[kind] - some.filter((q) => ticked.includes(q.key)).length;
        const group = kind === "skill" ? "skills" : "study, interests and goals";
        return (
          <fieldset key={kind}>
            <legend>{title}</legend>
            {capacity[kind] < some.length && (
              <p className="fine" role="status">
                {capacity[kind] === 0
                  ? <>No room for more {group}. <a href="#profile">Edit your profile</a> to free a place.</>
                  : remaining > 0
                    ? `You can select ${remaining} more here.`
                    : "Limit reached. Untick an answer to choose another."}
              </p>
            )}
            <div className="chips">
              {some.map((q) => {
                const on = ticked.includes(q.key);
                return (
                  <label key={q.key} className="chip ask">
                    <input
                      type="checkbox"
                      checked={on}
                      disabled={!on && remaining <= 0}
                      onChange={() => {
                        setRejected(false);
                        setTicked((now) => (on ? now.filter((k) => k !== q.key) : [...now, q.key]));
                      }}
                    />
                    <Marker status={on ? "has_skill" : "unknown"} />
                    {shortName(q.name).replace(/\.$/, "")}
                  </label>
                );
              })}
            </div>
          </fieldset>
        );
      })}
      {rejected && (
        <p role="alert">Nothing was added. Untick an answer or make room in your profile.</p>
      )}
      <div className="row">
        <button
          type="button"
          className="button small primary"
          disabled={!ticked.length}
          onClick={update}
        >
          Update my matches
        </button>
        <a href="#profile">Add something else</a>
      </div>
    </div>
  );
}

/** Say what was left out of matching and why, so nothing disappears silently. */
export function LeftOut({
  data,
  ranked,
  profile,
}: {
  data: Matches;
  /** The answers these matches were made from. */
  ranked: StudentProfile;
  /** The answers now. A later "not yet" is left out too, without changing the list. */
  profile: StudentProfile;
}) {
  const { tools, twice, unlisted } = leftOut(data, ranked);
  const known = new Set(ranked.skills.map((s) => nameKey(s.name)));
  const answered = profile.skills
    .filter((s) => s.possession !== "has_skill")
    .map((s) => shortName(s.name));
  const notes = data.excluded.filter((name) => !known.has(nameKey(name)));
  const parts = [
    // With no matches at all, the notice above has already said this.
    tools.length > 0 &&
      data.suggestions.length > 0 &&
      `${listNames(tools)} ${tools.length === 1 ? "counts when you compare careers, but doesn’t" : "count when you compare careers, but don’t"} change your matches yet.`,
    twice.length > 0 &&
      `${listNames(twice)} ${twice.length === 1 ? "was" : "were"} left out because your profile has two different answers.`,
    unlisted.length > 0 &&
      `${listNames(unlisted)} ${unlisted.length === 1 ? "isn’t" : "aren’t"} on the O*NET list we match with.`,
    answered.length &&
      `${listNames(answered)} ${answered.length === 1 ? "was" : "were"} left out because you marked ${answered.length === 1 ? "it" : "them"} not yet or not sure.`,
    notes.length &&
      `Your notes (${notes.join(", ")}) don’t affect the order until you add them under “Study, interests and goals”.`,
  ].filter(Boolean);
  if (!parts.length) return null;
  return <p className="quiet left-out">{parts.join(" ")}</p>;
}
