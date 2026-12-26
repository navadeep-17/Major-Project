import { useEffect, useRef, useState } from "react";
import type { Proficiency, SkillPossession } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Marker } from "../../components/Marker";
import { focusNext } from "../../lib/focus";
import { unusedInRanking } from "../../lib/ranking";
import { shortName } from "../../lib/text";
import type { SkillEntry } from "../../state/draft";
import { lineColour, useStore } from "../../state/store";

const groups: [SkillPossession, string, string][] = [
  ["has_skill", "Skills you have", "These are used to find your matches."],
  ["does_not_have_skill", "Not yet", "Never used to find matches. You can add these to a learning plan."],
  ["unknown", "Not sure", "Left out of matching until you decide."],
];
const levels: [Proficiency, string][] = [
  ["unknown", "Not rated"],
  ["beginner", "Beginner"],
  ["intermediate", "Intermediate"],
  ["advanced", "Advanced"],
];
const answers: [SkillPossession, string][] = [
  ["has_skill", "I have this"],
  ["does_not_have_skill", "Not yet"],
  ["unknown", "Not sure"],
];

export function SkillList() {
  const { draft } = useStore();
  const [editing, setEditing] = useState<number | null>(null);
  // Changing an answer moves the skill to another group. Carry keyboard focus along with it.
  const moved = useRef(false);
  const list = useRef<HTMLDivElement>(null);
  // A removed skill's number can be used again, and its editor mustn't open for the new skill.
  useEffect(() => {
    if (editing !== null && !draft.skills.some((s) => s.id === editing)) setEditing(null);
  }, [draft.skills, editing]);
  if (!draft.skills.length) return null;
  const chip = (skill: SkillEntry | undefined, part: string) =>
    skill && list.current?.querySelector<HTMLElement>(`[data-id="${skill.id}"] ${part}`);
  return (
    <div ref={list} className="skill-groups">
      {groups.map(([status, title, help]) => {
        const skills = draft.skills.filter((s) => s.possession === status);
        if (!skills.length) return null;
        const open = skills.find((s) => s.id === editing);
        return (
          <section key={status} className="skill-group" data-group={status}>
            <h3>
              {title} <span className="count">{skills.length}</span>
            </h3>
            <p className="quiet">
              {help}
              {status === "has_skill" &&
                skills.some((s) => s.canonical_element_id?.startsWith("sw:")) &&
                " A few tools don’t change them yet."}
            </p>
            <ul className="chips">
              {skills.map((skill, i) => (
                <Chip
                  key={skill.id}
                  skill={skill}
                  open={editing === skill.id}
                  toggle={() => setEditing(editing === skill.id ? null : skill.id)}
                  removed={() => {
                    const near = skills[i + 1] ?? skills[i - 1];
                    focusNext(
                      () =>
                        chip(near, ".chip-remove") ??
                        document.querySelector<HTMLElement>("[name=way]:checked"),
                    );
                  }}
                />
              ))}
            </ul>
            {open && (
              <Editor
                key={open.id}
                skill={open}
                moved={moved}
                close={() => {
                  setEditing(null);
                  chip(open, "button")?.focus();
                }}
              />
            )}
          </section>
        );
      })}
    </div>
  );
}

function Chip({
  skill,
  open,
  toggle,
  removed,
}: {
  skill: SkillEntry;
  open: boolean;
  toggle: () => void;
  removed: () => void;
}) {
  const { removeSkill } = useStore();
  const notes = [
    skill.proficiency !== "unknown" && skill.proficiency,
    skill.source === "resume_self_reported" && "from résumé",
    !skill.canonical_element_id && "not matched",
    skill.possession === "has_skill" && unusedInRanking(skill) && "doesn’t change matches yet",
  ].filter(Boolean);
  return (
    <li className="chip" data-skill={skill.name} data-id={skill.id}>
      <button type="button" aria-expanded={open} onClick={toggle} title={skill.name}>
        <Marker status={skill.possession} colour={lineColour(skill)} />
        <span>
          {shortName(skill.name)}
          {notes.length > 0 && <small> {notes.join(", ")}</small>}
        </span>
        <span className="sr-only">Edit</span>
      </button>
      <button
        type="button"
        className="chip-remove"
        aria-label={`Remove ${skill.name}`}
        onClick={() => {
          removeSkill(skill);
          removed();
        }}
      >
        <Icon name="close" size={14} />
      </button>
    </li>
  );
}

function Editor({
  skill,
  moved,
  close,
}: {
  skill: SkillEntry;
  moved: React.RefObject<boolean>;
  close: () => void;
}) {
  const { patchSkill } = useStore();
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (moved.current) box.current?.querySelector<HTMLInputElement>("input:checked")?.focus();
    moved.current = false;
  }, [moved]);
  const name = shortName(skill.name);
  return (
    <div ref={box} className="skill-editor" role="group" aria-label={`Edit ${name}`}>
      <fieldset>
        <legend>Do you have {name}?</legend>
        <div className="segments">
          {answers.map(([value, label]) => (
            <label key={value}>
              <input
                type="radio"
                name={`possession-${skill.id}`}
                checked={skill.possession === value}
                onChange={() => {
                  moved.current = true;
                  patchSkill(skill.id, { possession: value });
                }}
              />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      {skill.possession === "has_skill" && (
        <fieldset>
          <legend>How comfortable are you with it? (optional)</legend>
          <div className="segments">
            {levels.map(([value, label]) => (
              <label key={value}>
                <input
                  type="radio"
                  name={`level-${skill.id}`}
                  checked={skill.proficiency === value}
                  onChange={() => patchSkill(skill.id, { proficiency: value })}
                />
                {label}
              </label>
            ))}
          </div>
          <p className="fine">Kept with your profile. It doesn’t change your matches.</p>
        </fieldset>
      )}
      <p className="fine">
        This is your own view. Nobody has tested or verified it.
      </p>
      <button type="button" className="button small" onClick={close}>
        Done
      </button>
    </div>
  );
}
