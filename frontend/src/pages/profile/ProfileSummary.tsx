import { Save } from "../../components/Save";
import { unusedInRanking } from "../../lib/ranking";
import { count, shortName } from "../../lib/text";
import { lineColour, useStore } from "../../state/store";

const ROW = 34;
const GAP = 11;

/** The student's skills drawn as lines that gather and run down to the matches button. */
export function ProfileSummary({
  submit,
  pending,
  loose: unadded,
}: {
  submit: () => void;
  pending: boolean;
  /** A skill that was typed but never added. */
  loose: string;
}) {
  const { draft, profile } = useStore();
  const owned = draft.skills.filter((s) => s.possession === "has_skill");
  const have = owned.filter((s) => s.canonical_element_id);
  const loose = owned.length - have.length;
  const shown = have.slice(0, 10);
  const others = draft.skills.length - owned.length;
  const height = shown.length * ROW + 26;
  const width = 40 + shown.length * GAP;
  return (
    <aside className="profile-summary" aria-label="Your profile so far">
      <h2>{have.length ? `${count(have.length, "skill")} on your map` : "Your map is empty"}</h2>
      {have.length ? (
        <div className="summary-lines" style={{ height }}>
          <ul>
            {shown.map((skill) => (
              <li key={skill.id} title={skill.name}>
                {shortName(skill.name)}
              </li>
            ))}
          </ul>
          <svg width={width} height={height} aria-hidden="true">
            {shown.map((skill, i) => {
              const y = i * ROW + ROW / 2;
              // The first row takes the outside track, so no two lines cross.
              const x = 24 + (shown.length - i) * GAP;
              return (
                <g key={skill.id} stroke={lineColour(skill)} fill="none">
                  <path
                    d={`M9 ${y}H${x - 9}q9 0 9 9V${height}`}
                    strokeWidth="5"
                    strokeLinecap="butt"
                  />
                  <circle cx="9" cy={y} r="6" fill="var(--paper)" strokeWidth="4" />
                </g>
              );
            })}
          </svg>
        </div>
      ) : (
        <p>Each skill you add becomes a line. We follow the lines to careers that use them.</p>
      )}
      {have.length > shown.length && (
        <p className="quiet">and {have.length - shown.length} more</p>
      )}
      <div className="find" data-ready={owned.length > 0 || undefined}>
        {unadded && (
          <p role="alert">
            “{unadded}” isn’t added yet. Add it above, or press again to continue without it.
          </p>
        )}
        <button
          type="button"
          className="button primary wide find-matches"
          disabled={!owned.length || pending}
          onClick={submit}
        >
          {pending ? "Checking your answers…" : "See my matches"}
        </button>
      </div>
      {!owned.length && <p className="quiet">Add one skill you have to continue.</p>}
      {have.length > 0 && have.every(unusedInRanking) && (
        <p className="quiet">
          Add another skill to get matches.{" "}
          {have.length === 1 ? "The tool you added doesn’t" : "The tools you added don’t"} change
          them yet.
        </p>
      )}
      {(others > 0 || loose > 0 || draft.contexts.length > 0) && (
        <p className="quiet">
          {[
            draft.contexts.length && `${count(draft.contexts.length, "interest or subject", "interests and subjects")} added`,
            loose && `${count(loose, "skill")} kept as a note, not matched to careers`,
            others && `${count(others, "skill")} marked not yet or not sure`,
          ]
            .filter(Boolean)
            .join(". ")}
          .
        </p>
      )}
      <Save path="profile" label="Save my profile" body={profile} />
      <p className="fine">
        Nothing is stored unless you save it to an account. Refreshing this page clears it.
      </p>
    </aside>
  );
}
