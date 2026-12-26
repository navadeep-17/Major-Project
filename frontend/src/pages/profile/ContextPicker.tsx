import { useRef, useState } from "react";
import { findContext, type ContextOption } from "../../api/concepts";
import { Combobox, type Option } from "../../components/Combobox";
import { Icon } from "../../components/Icon";
import { focusNext } from "../../lib/focus";
import { splitEntries } from "../../lib/text";
import { MAX_CONTEXTS, type Details } from "../../state/draft";
import { useStore } from "../../state/store";

/** Each role is sent as its id. `from` names the note a student may already have filled in. */
export const roles: { id: string; label: string; from?: keyof Details }[] = [
  { id: "field", label: "My field of study is", from: "field_of_study" },
  { id: "subject", label: "I’ve taken a class in", from: "subjects" },
  { id: "knowledge", label: "I already know about" },
  { id: "activity", label: "I enjoy", from: "preferred_activities" },
  { id: "interest", label: "I’m interested in", from: "interests" },
  { id: "domain", label: "I’d like to explore" },
  { id: "career", label: "My career goal involves", from: "goals" },
  { id: "learning", label: "I want to learn", from: "goals" },
];
/** Typed notes reach a match under their own names. */
const notes: Record<string, string> = { interests: "interest", preferred_activities: "activity" };
export const roleLabel = (id: string) =>
  roles.find((r) => r.id === (notes[id] ?? id))?.label ?? id;

export function ContextPicker() {
  const { draft, setContexts } = useStore();
  const [role, setRole] = useState("field");
  const [text, setText] = useState("");
  const [message, setMessage] = useState("");
  const input = useRef<HTMLInputElement>(null);
  const items = draft.contexts;
  const from = roles.find((r) => r.id === role)?.from;
  const notes = from ? splitEntries(draft.details[from]).slice(0, 4) : [];

  async function search(query: string, signal: AbortSignal): Promise<Option<ContextOption>[]> {
    const found = await findContext(query, signal);
    return found.map((o) => {
      const used = items.some((i) => i.key === o.key && i.role === role);
      return {
        key: o.key,
        value: o,
        label: o.name.replace(/\.$/, ""),
        detail: used ? "Already added" : o.kind === "Knowledge" ? "Knowledge area" : "Work activity",
        disabled: used,
      };
    });
  }
  return (
    <div className="stack">
      {items.length < MAX_CONTEXTS ? (
        <div className="context-entry">
          <label className="field">
            About you
            <select value={role} onChange={(e) => setRole(e.target.value)}>
              {roles.map((r) => (
                <option key={r.id} value={r.id}>
                  {r.label}
                </option>
              ))}
            </select>
          </label>
          <Combobox
            name="context"
            label="Subject or activity"
            placeholder="Try biology, or design software"
            inputRef={input}
            text={text}
            onText={(next) => {
              setText(next);
              setMessage("");
            }}
            search={search}
            onPick={(o) => {
              setContexts([...items, { role, key: o.key, name: o.name, confirmed: true }]);
              setText("");
              setMessage(`${o.name.replace(/\.$/, "")} added.`);
            }}
            onRaw={() =>
              setMessage("Nothing close enough was found. Try a school subject or a task.")
            }
          />
        </div>
      ) : (
        <p>You’ve added {MAX_CONTEXTS}. Remove one to add another.</p>
      )}
      {notes.length > 0 && (
        <p className="row quiet">
          From your notes
          {notes.map((note) => (
            <button
              key={note}
              type="button"
              className="button small"
              onClick={() => {
                input.current?.focus();
                setText(note.slice(0, 120));
              }}
            >
              {note}
            </button>
          ))}
        </p>
      )}
      <p role="status" className={message ? "" : "sr-only"}>
        {message}
      </p>
      {items.length > 0 && (
        <ul className="context-list">
          {items.map((item, index) => (
            <li key={item.role + item.key}>
              <span>
                <span className="quiet">{roleLabel(item.role)}</span>{" "}
                <strong>{item.name.replace(/\.$/, "")}</strong>
              </span>
              <button
                type="button"
                className="icon-button"
                aria-label={`Remove ${item.name}`}
                onClick={() => {
                  setContexts(items.filter((_, i) => i !== index));
                  focusNext(() => input.current);
                }}
              >
                <Icon name="close" size={16} />
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
