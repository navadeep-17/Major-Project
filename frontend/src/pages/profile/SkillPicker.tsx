import { useEffect, useRef, useState } from "react";
import { findSkills, isExact, type Concept } from "../../api/concepts";
import type { SkillPossession } from "../../api/types";
import { Combobox, type Option } from "../../components/Combobox";
import { Marker } from "../../components/Marker";
import { nameKey, shortName } from "../../lib/text";
import { findSkill, MAX_SKILLS } from "../../state/draft";
import { useStore } from "../../state/store";

type Staged = Pick<Concept, "name" | "description"> & { element_id?: string };

/** Everyday phrasings for students who don't know what a "skill" is called. Each one runs the same
 *  lookup and confirmation as typing. */
const starters = [
  ["I write reports or essays", "Writing"],
  ["I code", "Programming"],
  ["I listen and help people talk things through", "Active Listening"],
  ["I solve maths problems", "Mathematics"],
  ["I explain things to others", "Instructing"],
  ["I use spreadsheets", "Microsoft Excel"],
] as const;

const answers: [SkillPossession, string][] = [
  ["has_skill", "I have this"],
  ["does_not_have_skill", "Not yet"],
  ["unknown", "Not sure"],
];

export function SkillPicker({
  onPasteList,
  onLoose,
}: {
  onPasteList: (text: string) => void;
  /** Reports words typed or picked but not yet added, so they aren't lost without a word. */
  onLoose: (text: string) => void;
}) {
  const { draft, putSkill, staged, stage } = useStore();
  const [text, setText] = useState("");
  const [waiting, setWaiting] = useState<Staged | null>(staged);
  const [message, setMessage] = useState("");
  const [answered, setAnswered] = useState<SkillPossession>("has_skill");
  const input = useRef<HTMLInputElement>(null);
  const confirm = useRef<HTMLButtonElement>(null);
  const full = draft.skills.length >= MAX_SKILLS;
  const existing = waiting
    ? findSkill(draft.skills, { name: waiting.name, canonical_element_id: waiting.element_id })
    : undefined;

  useEffect(() => {
    if (staged) stage(null);
  }, [staged, stage]);
  useEffect(() => {
    if (waiting) confirm.current?.focus();
  }, [waiting]);

  const loose = waiting ? shortName(waiting.name) : text.trim();
  useEffect(() => onLoose(loose), [loose, onLoose]);

  async function search(query: string, signal: AbortSignal): Promise<Option<Staged>[]> {
    const found = await findSkills(query, signal);
    const options: Option<Staged>[] = found.map((c) => ({
      key: c.element_id,
      value: c,
      label: shortName(c.name),
      detail:
        shortName(c.name) === c.name
          ? c.description
          : `${c.name.replace(/ [A-Z0-9]+$/, "")}. ${c.description ?? ""}`,
    }));
    if (!found.some(isExact))
      options.push({
        key: "raw",
        value: { name: query, description: null },
        label: `Keep “${query}” as written`,
        detail: "It stays on your profile but can’t be used to find matches",
      });
    return options;
  }

  function choose(value: Staged) {
    setWaiting(value);
    setMessage("");
  }
  function answer(possession: SkillPossession) {
    if (!waiting) return;
    putSkill({
      name: waiting.name,
      canonical_element_id: waiting.element_id,
      possession,
      proficiency: "unknown",
      source: "self_reported",
    });
    const label = shortName(waiting.name);
    setMessage(
      possession === "has_skill"
        ? `${label} added to the skills you have.`
        : possession === "unknown"
          ? `${label} noted as not sure.`
          : `${label} noted as not yet.`,
    );
    setAnswered(possession);
    setWaiting(null);
    setText("");
    input.current?.focus();
  }

  if (full)
    return <p>You’ve reached {MAX_SKILLS} skills. Remove one to add another.</p>;
  return (
    <div className="stack skill-picker">
      <Combobox
        name="skill"
        label="Skill or tool"
        hint="One at a time, or paste a whole list."
        placeholder="Try Python, Writing or Excel"
        inputRef={input}
        text={text}
        onText={(next) => {
          // Changing the words cancels an unanswered question about the earlier ones.
          setText(next);
          setWaiting(null);
          setMessage("");
        }}
        search={search}
        onPick={choose}
        pickOnEnter={(o) => {
          const typed = nameKey(text);
          return (
            nameKey(o.value.name) === typed ||
            nameKey(o.label) === typed ||
            nameKey(o.value.name).endsWith(" " + typed)
          );
        }}
        onRaw={(raw) => choose({ name: raw, description: null })}
        onPasteList={onPasteList}
      />
      {waiting && (
        <div className="confirm-skill" role="group" aria-labelledby="confirm-skill">
          <div>
            <h3 id="confirm-skill">{shortName(waiting.name)}</h3>
            {waiting.element_id ? (
              waiting.description && <p className="quiet">{waiting.description}</p>
            ) : (
              <p className="quiet">
                This isn’t matched to a listed skill, so it may not count towards matches.
              </p>
            )}
            {existing && (
              <p className="quiet">
                Already on your list. Choosing again replaces your earlier answer.
              </p>
            )}
          </div>
          <div className="row">
            {answers.map(([possession, label], i) => (
              <button
                key={possession}
                ref={i ? undefined : confirm}
                type="button"
                className={i ? "button" : "button primary"}
                onClick={() => answer(possession)}
              >
                {label}
              </button>
            ))}
            <button
              type="button"
              className="link-button"
              onClick={() => {
                setWaiting(null);
                input.current?.focus();
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      )}
      <p role="status" className={message ? "added" : "sr-only"}>
        {message && <Marker status={answered} />}
        {message}
      </p>
      {!draft.skills.length && !waiting && (
        <div className="starters">
          <p>Not sure what counts? Pick something that sounds like you.</p>
          <ul className="row">
            {starters.map(([phrase, name]) => (
              <li key={name}>
                <button
                  type="button"
                  className="button small"
                  onClick={async () => {
                    try {
                      const found = await findSkills(name, AbortSignal.timeout(30_000));
                      choose(found.find(isExact) ?? { name, description: null });
                    } catch {
                      choose({ name, description: null });
                    }
                  }}
                >
                  {phrase}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
