import { useState } from "react";
import type { Candidate } from "../../api/resumes";
import { chosenSkill, type Row } from "../../api/resumes";
import { unrankedNote } from "../../lib/ranking";
import { nameKey, shortName } from "../../lib/text";
import { findSkill, type SkillEntry } from "../../state/draft";
import { useStore } from "../../state/store";

const matchWords = {
  exact: "Same name",
  ambiguous: "Could mean more than one thing",
  candidates: "Close match, please check",
};
const earlier: Record<SkillEntry["possession"], string> = {
  has_skill: "Already on your list as a skill you have.",
  does_not_have_skill: "You already said “not yet” to this one.",
  unknown: "Already on your list as not sure.",
};
const option = (c: Candidate) => (
  <option key={c.element_id} value={c.element_id}>
    {c.name}
  </option>
);

/** One found skill: the student's own words, the concept it may mean, and an explicit tick. */
export function SkillReview({
  row,
  change,
}: {
  row: Row;
  change: (patch: Partial<Row>) => void;
}) {
  const { draft, patchSkill } = useStore();
  const chosen = chosenSkill(row);
  const existing =
    chosen &&
    findSkill(draft.skills, { name: chosen.name, canonical_element_id: chosen.element_id });
  const [correcting, setCorrecting] = useState(false);
  const settled = row.match === "exact" && row.choices?.length === 1 && !correcting;
  return (
    <li className="review-row" data-match={row.match}>
      <div className="stack stack-sm">
        <p>
          <strong>“{row.text}”</strong>{" "}
          <span className="quiet">
            {row.line ? `line ${row.line}. ` : ""}
            {row.match ? matchWords[row.match] : "No listed skill found"}
          </span>
        </p>
        {settled ? (
          <p className="quiet">
            {chosen && nameKey(chosen.name) !== nameKey(row.text) && (
              <strong>{shortName(chosen.name)}. </strong>
            )}
            {chosen?.description}{" "}
            {!!row.alternatives?.length && (
              <button type="button" className="link-button" onClick={() => setCorrecting(true)}>
                Not what you meant?
              </button>
            )}
          </p>
        ) : (
          <>
            <select
              aria-label={`What “${row.text}” means`}
              value={row.selected}
              onChange={(e) => change({ selected: e.target.value, include: false })}
            >
              <option value="">Choose what this means</option>
              {row.choices?.map(option)}
              {!!row.alternatives?.length && (
                <optgroup label="Something else on the list">
                  {row.alternatives.map(option)}
                </optgroup>
              )}
            </select>
            {chosen?.description && <p className="quiet">{chosen.description}</p>}
          </>
        )}
        {chosen?.used_in_ranking === null && (
          <p className="quiet">We couldn’t check whether this skill affects your matches.</p>
        )}
        {chosen?.used_in_ranking === false && <p className="quiet">{unrankedNote}</p>}
        {existing && (
          <p className="conflict">
            {earlier[existing.possession]}{" "}
            {existing.possession === "has_skill" ? (
              "Nothing to add."
            ) : (
              <button
                type="button"
                className="link-button"
                onClick={() => patchSkill(existing.id, { possession: "has_skill" })}
              >
                Change it to “I have this”
              </button>
            )}
          </p>
        )}
      </div>
      <label className="check">
        <input
          type="checkbox"
          checked={row.include}
          disabled={!chosen || (!!existing && !row.include)}
          onChange={(e) => change({ include: e.target.checked })}
        />
        I have this
      </label>
    </li>
  );
}
