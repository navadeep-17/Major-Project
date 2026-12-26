import { useEffect, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import { focusNext } from "../../lib/focus";
import { go } from "../../router";
import { useStore } from "../../state/store";
import { Background } from "./Background";
import { BulkAdd } from "./BulkAdd";
import { ContextPicker } from "./ContextPicker";
import { ProfileSummary } from "./ProfileSummary";
import { ResumeImport } from "./ResumeImport";
import { SkillList } from "./SkillList";
import { SkillPicker } from "./SkillPicker";

const ways = [
  ["type", "Type a skill"],
  ["list", "Paste a list"],
  ["resume", "Use my résumé"],
] as const;
type Way = (typeof ways)[number][0];

export function ProfilePage({ start }: { start?: string }) {
  const { draft, clear, explore } = useStore();
  const [way, setWay] = useState<Way>(start === "resume" ? "resume" : "type");
  const [pasted, setPasted] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState(false);
  const [loose, setLoose] = useState("");
  const [warned, setWarned] = useState("");
  const [error, setError] = useState<ApiError | null>(null);
  const problem = useRef<HTMLHeadingElement>(null);
  const added = useRef<HTMLParagraphElement>(null);
  const here = useRef(true);
  useEffect(() => {
    here.current = true;
    return () => {
      here.current = false;
    };
  }, []);
  useEffect(() => {
    if (start === "resume") setWay("resume");
  }, [start]);
  // The button that added them is gone, so the keyboard continues from the result.
  useEffect(() => {
    if (notice) added.current?.focus();
  }, [notice]);
  useEffect(() => {
    if (error) problem.current?.focus();
  }, [error]);
  // Any edit makes the earlier message out of date.
  useEffect(() => setError(null), [draft]);

  async function submit() {
    if (pending) return;
    // Say so once when a typed skill hasn't been added. A second press goes ahead without it.
    if (way === "type" && loose && warned !== loose) {
      setWarned(loose);
      return;
    }
    setPending(true);
    setError(null);
    try {
      await explore();
      // The student may have opened another page while the answers were checked.
      if (here.current) go("results");
    } catch (issue) {
      setError(
        issue instanceof ApiError ? issue : new ApiError("Something went wrong. Try again."),
      );
      setPending(false);
    }
  }
  const finish = (message: string) => {
    setNotice(message);
    setPasted("");
    setWay("type");
  };
  const empty = !draft.skills.length && !draft.contexts.length;

  return (
    <div className="page profile">
      <header className="page-head">
        <h1>Build your profile</h1>
        <p>Start with things you can do. A class, a project or a hobby all count.</p>
      </header>
      <div className="profile-columns">
        <div className="stack stack-lg">
          {error && (
            <div role="alert" className="notice error profile-error">
              <h2 ref={problem} tabIndex={-1}>
                {error.title}
              </h2>
              <p>{error.message}</p>
              {error.fields.length > 0 && (
                <ul>
                  {error.fields.map((issue, i) => (
                    <li key={i}>
                      <strong>{issue.field}</strong> {issue.message}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          )}
          <section className="panel stack" aria-labelledby="skills-title">
            <h2 id="skills-title">Skills and tools</h2>
            <fieldset>
              <legend className="sr-only">How to add skills</legend>
              <div className="segments">
                {ways.map(([id, label]) => (
                  <label key={id}>
                    <input
                      type="radio"
                      name="way"
                      value={id}
                      checked={way === id}
                      onChange={() => {
                        setWay(id);
                        setNotice("");
                      }}
                    />
                    {label}
                  </label>
                ))}
              </div>
            </fieldset>
            {notice && (
              <p role="status" ref={added} tabIndex={-1}>
                {notice}
              </p>
            )}
            {way === "type" && (
              <SkillPicker
                onLoose={setLoose}
                onPasteList={(text) => {
                  setPasted(text);
                  setWay("list");
                }}
              />
            )}
            {way === "list" && <BulkAdd key={pasted} initial={pasted} done={finish} />}
            {way === "resume" && <ResumeImport done={finish} />}
          </section>
          <SkillList />
          <section className="stack" aria-labelledby="context-title">
            <div>
              <h2 id="context-title">Study, interests and goals</h2>
              <p className="quiet">
                Optional. These steer the order of your matches. They never rule a career out, and
                studying something doesn’t count as a skill.
              </p>
            </div>
            <ContextPicker />
          </section>
          <section className="stack" aria-labelledby="background-title">
            <div>
              <h2 id="background-title">More about you</h2>
              <p className="quiet">
                Optional notes to keep with your profile. To steer your matches, add subjects and
                interests above.
              </p>
            </div>
            <Background />
          </section>
          {!empty && (
            <p>
              <button
                type="button"
                className="link-button"
                onClick={() => {
                  if (confirm("Clear everything on this page? Saved profiles are not affected.")) {
                    clear();
                    setNotice("");
                    focusNext(() => document.querySelector<HTMLElement>("[name=way]:checked"));
                  }
                }}
              >
                Clear this profile
              </button>
            </p>
          )}
        </div>
        <ProfileSummary
          submit={submit}
          pending={pending}
          loose={way === "type" && warned === loose ? loose : ""}
        />
      </div>
    </div>
  );
}
