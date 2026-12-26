import { useEffect, useRef, useState } from "react";
import { findMany, isExact } from "../../api/concepts";
import { additions, type Row } from "../../api/resumes";
import { Loading } from "../../components/Notice";
import { nameKey, splitEntries } from "../../lib/text";
import { findSkill } from "../../state/draft";
import { useStore } from "../../state/store";
import { SkillReview } from "./ReviewRows";

/** Paste many skills, then confirm each one. Nothing is ticked for the student. */
export function BulkAdd({ initial, done }: { initial: string; done: (message: string) => void }) {
  const { draft, merge } = useStore();
  const [text, setText] = useState(initial);
  const [rows, setRows] = useState<Row[] | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (rows) heading.current?.focus();
  }, [!!rows]);
  useEffect(() => {
    if (initial) void match(initial);
    return () => active.current?.abort();
    // Run once for a list pasted into the single-skill box.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const terms = (value: string) => {
    const seen = new Set<string>();
    return splitEntries(value)
      .map((t) => t.slice(0, 120))
      .filter((t) => !seen.has(nameKey(t)) && seen.add(nameKey(t)))
      .slice(0, 50);
  };
  async function match(value: string) {
    const list = terms(value);
    if (!list.length) return;
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    try {
      const found = await findMany(list, controller.signal);
      if (controller.signal.aborted) return;
      setRows(
        list.map((term, i): Row => {
          const choices = found[i];
          const exact = choices.length === 1 && isExact(choices[0]);
          return {
            field: "skills",
            line: 0,
            text: term,
            include: false,
            choices,
            match: exact
              ? "exact"
              : choices.length
                ? choices.every(isExact)
                  ? "ambiguous"
                  : "candidates"
                : undefined,
            selected: exact ? choices[0].element_id : "",
          };
        }),
      );
    } catch {
      if (!controller.signal.aborted)
        setError("Skill lookup isn’t available right now. Your list is still here.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  const usable = rows?.filter((r) => r.choices?.length) ?? [];
  const missing = rows?.filter((r) => !r.choices?.length) ?? [];
  const chosen = usable.filter((r) => r.include);
  const sure = usable.filter(
    (r) =>
      r.match === "exact" &&
      !findSkill(draft.skills, {
        name: r.choices![0].name,
        canonical_element_id: r.choices![0].element_id,
      }),
  );
  const change = (target: Row, patch: Partial<Row>) => {
    setError("");
    setRows((all) => all?.map((r) => (r === target ? { ...r, ...patch } : r)) ?? null);
  };
  function add() {
    try {
      const changes = additions(chosen);
      merge({
        ...changes,
        skills: changes.skills.map((s) => ({ ...s, source: "self_reported" })),
      });
      done(`${chosen.length} added to the skills you have.`);
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Check your choices.");
    }
  }
  return (
    <div className="stack bulk">
      <label className="field">
        Your list
        <small>Separate skills with commas or new lines. Up to 50 at a time.</small>
        <textarea
          name="bulk"
          rows={3}
          value={text}
          placeholder="Python, SQL, writing, active listening"
          onChange={(e) => {
            // The answers on their way are for the earlier list.
            active.current?.abort();
            setBusy(false);
            setText(e.target.value);
            setRows(null);
          }}
        />
      </label>
      {!rows && (
        <div className="row">
          <button
            type="button"
            className="button primary"
            disabled={busy || !terms(text).length}
            onClick={() => match(text)}
          >
            Find these skills
          </button>
        </div>
      )}
      {busy && <Loading>Looking up each skill</Loading>}
      {rows && (
        <>
          <div className="row spread">
            <h3 ref={heading} tabIndex={-1}>
              Tick the ones you have
            </h3>
            {sure.length > 1 && (
              <button
                type="button"
                className="button small"
                onClick={() =>
                  setRows(rows.map((r) => (sure.includes(r) ? { ...r, include: true } : r)))
                }
              >
                Tick all {sure.length} with the same name
              </button>
            )}
          </div>
          <ul className="review">
            {usable.map((row) => (
              <SkillReview key={row.text} row={row} change={(patch) => change(row, patch)} />
            ))}
          </ul>
          {missing.length > 0 && (
            <p className="quiet">
              No listed skill found for {missing.map((r) => `“${r.text}”`).join(", ")}. Try a more
              specific name.
            </p>
          )}
          <div className="row">
            <button
              type="button"
              className="button primary"
              disabled={!chosen.length}
              onClick={add}
            >
              Add {chosen.length || ""} to my skills
            </button>
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="notice error">
          {error}
        </p>
      )}
    </div>
  );
}
