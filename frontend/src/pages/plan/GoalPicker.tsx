import { useState } from "react";
import type { Analysis, Comparison, Technical } from "../../api/skillGaps";
import { Marker } from "../../components/Marker";
import { demandNote, orderTools, standing } from "../../lib/standing";
import { count, importanceWord, shortName } from "../../lib/text";
import { findSkill } from "../../state/draft";
import { lineColour, useStore } from "../../state/store";

const SHOWN = 12;

/** Choose what to learn. Only skills the student said they lack start ticked, unless the student
 *  already made their own choice. */
export function GoalPicker({
  data,
  disabled,
  chosen,
}: {
  data: Analysis;
  disabled: boolean;
  chosen?: string[];
}) {
  const { next, laterNo, ask, askMinor, have } = standing(data);
  const tools = orderTools(data);
  const [filter, setFilter] = useState("");
  // Tools the student ticked stay in view, whatever the search says.
  const [kept, setKept] = useState<string[]>(chosen ?? []);
  const found = tools.filter((t) => t.name.toLowerCase().includes(filter.trim().toLowerCase()));
  const visible = new Set([...found.slice(0, SHOWN).map((t) => t.element_id), ...kept]);
  const ticked = new Set(chosen ?? data.learning_need_ids);
  // The server may point out where to start. Those stay suggestions, never assumptions.
  const first = new Set(data.suggested_goal_ids ?? []);
  const suggested = (rows: Comparison[]) => rows.filter((r) => first.has(r.element_id));
  const others = (rows: Comparison[]) => rows.filter((r) => !first.has(r.element_id));
  const goal = (row: Comparison | Technical, hidden = false) => (
    <Goal key={row.element_id} row={row} ticked={ticked.has(row.element_id)} hidden={hidden} />
  );
  const lead = ask.length ? [...suggested(ask), ...others(ask)] : [];
  return (
    <fieldset className="stack goals" disabled={disabled}>
      <legend>
        <h2>Choose what to learn</h2>
      </legend>
      {next.length > 0 ? (
        <div className="goal-group">
          <h3>You said not yet, and it matters here</h3>
          <p className="quiet">Already ticked for you. Untick anything you’d rather leave.</p>
          <ul className="goal-list">{next.map((row) => goal(row))}</ul>
        </div>
      ) : (
        <p className="quiet">
          Nothing is ticked yet, because you haven’t told us about an important skill you’re missing.
          Tick anything you’d like to practise.
        </p>
      )}
      {lead.length > 0 && (
        <div className="goal-group">
          <h3>Important here, and you haven’t said</h3>
          <p className="quiet">You may already have these. Tick the ones you want to work on.</p>
          <ul className="goal-list">{lead.map((row) => goal(row))}</ul>
        </div>
      )}
      <div>
        {have.length > 0 && (
          <details className="disclosure">
            <summary>
              Practise something you already have <span>{count(have.length, "skill")}</span>
            </summary>
            <div className="disclosure-body">
              <ul className="goal-list">{have.map((row) => goal(row))}</ul>
            </div>
          </details>
        )}
        {tools.length > 0 && (
          <details className="disclosure tool-goals">
            <summary>
              Learn a tool used in this work <span>{count(tools.length, "example")}</span>
            </summary>
            <div className="disclosure-body">
              <p className="quiet">
                Examples from US workplaces, not requirements. We don’t have a checked resource for
                every tool.
              </p>
              {tools.length > SHOWN && (
                <label className="field">
                  Find a tool
                  <input
                    type="search"
                    value={filter}
                    onChange={(e) => setFilter(e.target.value)}
                    onKeyDown={(e) => e.key === "Enter" && e.preventDefault()}
                  />
                </label>
              )}
              <ul
                className="goal-list"
                onChange={(event) => {
                  const { value, checked } = event.target as unknown as HTMLInputElement;
                  setKept((ids) => (checked ? [...ids, value] : ids.filter((id) => id !== value)));
                }}
              >
                {tools.map((row) => goal(row, !visible.has(row.element_id)))}
              </ul>
              <p className="quiet" role="status">
                {found.length
                  ? found.length > SHOWN &&
                    `Showing ${SHOWN} of ${found.length}. Search to find another.`
                  : "No tool with that name is listed for this career."}
              </p>
            </div>
          </details>
        )}
        {askMinor.length + laterNo.length > 0 && (
          <details className="disclosure">
            <summary>
              Skills that matter less here{" "}
              <span>{count(askMinor.length + laterNo.length, "skill")}</span>
            </summary>
            <div className="disclosure-body">
              <ul className="goal-list">{[...laterNo, ...askMinor].map((row) => goal(row))}</ul>
            </div>
          </details>
        )}
      </div>
    </fieldset>
  );
}

const words = {
  has_skill: "you have it",
  does_not_have_skill: "you said not yet",
  unknown: "you haven’t said",
};

function Goal({
  row,
  ticked,
  hidden,
}: {
  row: Comparison | Technical;
  ticked: boolean;
  hidden: boolean;
}) {
  const { draft } = useStore();
  const skill = findSkill(draft.skills, { name: row.name, canonical_element_id: row.element_id });
  const detail =
    "importance" in row.evidence
      ? importanceWord(row.evidence.importance)
      : demandNote(row as Technical) || row.evidence.category;
  return (
    <li hidden={hidden}>
      <label className="check" data-status={row.status} title={row.name}>
        <input
          type="checkbox"
          name="objective"
          value={row.element_id}
          defaultChecked={ticked}
        />
        <span>
          <strong>{shortName(row.name)}</strong>
          <small>{detail}</small>
        </span>
        <Marker status={row.status} colour={lineColour(skill)} />
        <span className="sr-only">{words[row.status]}</span>
      </label>
    </li>
  );
}
