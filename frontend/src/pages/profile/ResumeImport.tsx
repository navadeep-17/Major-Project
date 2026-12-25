import { useEffect, useRef, useState } from "react";
import { additions, reviewResume, sections, type Row } from "../../api/resumes";
import { Icon } from "../../components/Icon";
import { Loading } from "../../components/Notice";
import { useStore } from "../../state/store";
import { SkillReview } from "./ReviewRows";

const sectionNames = {
  qualifications: "Qualifications",
  projects: "Projects",
  certifications: "Certifications",
};

/** Read a résumé on the local server, then let the student confirm every single entry. */
export function ResumeImport({ done }: { done: (message: string) => void }) {
  const { merge } = useStore();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [consent, setConsent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  const input = useRef<HTMLInputElement>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => () => active.current?.abort(), []);
  useEffect(() => {
    if (rows) heading.current?.focus();
  }, [!!rows]);

  function choose(next: File | null) {
    setFile(next);
    setConsent(false);
    setError("");
  }
  function reset() {
    active.current?.abort();
    active.current = null;
    if (input.current) input.current.value = "";
    setFile(null);
    setRows(null);
    setBusy(false);
    setConsent(false);
    setError("");
  }
  async function review() {
    if (!file || !consent || busy) return;
    const controller = new AbortController();
    active.current = controller;
    setBusy(true);
    setError("");
    setConsent(false);
    setFile(null);
    if (input.current) input.current.value = "";
    try {
      const result = await reviewResume(file, controller.signal);
      if (!controller.signal.aborted) setRows(result);
    } catch (issue) {
      if (!controller.signal.aborted)
        setError(
          issue instanceof Error &&
            !(issue instanceof TypeError) &&
            !(issue instanceof DOMException)
            ? issue.message
            : "The review was interrupted. Try again, or type your skills instead.",
        );
    } finally {
      if (active.current === controller) setBusy(false);
    }
  }
  function change(target: Row, patch: Partial<Row>) {
    setRows((all) => all?.map((r) => (r === target ? { ...r, ...patch } : r)) ?? null);
    setError("");
  }
  const chosen = rows?.filter((row) => row.include) ?? [];
  function apply() {
    try {
      merge(additions(chosen));
      done(
        `${chosen.length} added from your résumé. Check them below. Nothing has been saved.`,
      );
    } catch (issue) {
      setError(issue instanceof Error ? issue.message : "Check your choices.");
    }
  }
  const skills = rows?.filter((r) => r.field === "skills") ?? [];

  return (
    <div className="stack resume" aria-busy={busy}>
      {!rows && !busy && (
        <>
          <label
            className="drop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              choose(e.dataTransfer.files[0] ?? null);
            }}
          >
            <Icon name="file" size={28} />
            <span>
              <strong>{file ? file.name : "Choose a résumé"}</strong>
              <small>
                {file ? "Ready to read" : "PDF or DOCX with selectable text, up to 2 MB"}
              </small>
            </span>
            <input
              ref={input}
              type="file"
              accept=".pdf,.docx"
              aria-label="Choose a résumé"
              onChange={(e) => choose(e.target.files?.[0] ?? null)}
            />
          </label>
          <p className="quiet">
            Remove your contact details first. The file is read in memory by this project’s own
            server. It isn’t saved and isn’t sent to Gemini.
          </p>
          <label className="check">
            <input
              type="checkbox"
              checked={consent}
              disabled={!file}
              onChange={(e) => setConsent(e.target.checked)}
            />
            I agree to this server reading my résumé for this review.
          </label>
          <div className="row">
            <button
              type="button"
              className="button primary"
              disabled={!file || !consent}
              onClick={review}
            >
              Read my résumé
            </button>
          </div>
        </>
      )}
      {busy && <Loading>Reading your résumé and looking for skills</Loading>}
      {rows && !rows.length && (
        <div className="notice">
          <h3>No skills found</h3>
          <p>
            Résumés with plain headings such as Skills, Education, Projects and Certifications work
            best. You can also type your skills instead.
          </p>
        </div>
      )}
      {!!rows?.length && (
        <>
          <div>
            <h3 ref={heading} tabIndex={-1}>
              Check what we found
            </h3>
            <p className="quiet">
              Nothing is added until you tick it. Matches can be wrong or incomplete, so tick a
              skill only if you have it. Take out personal details before adding notes.
            </p>
          </div>
          {skills.length > 0 && (
            <section className="stack stack-sm">
              <h4>Skills</h4>
              <ul className="review">
                {skills.map((row, i) => (
                  <SkillReview key={i} row={row} change={(patch) => change(row, patch)} />
                ))}
              </ul>
            </section>
          )}
          {sections.map((field) => {
            const entries = rows.filter((r) => r.field === field);
            return (
              entries.length > 0 && (
                <section key={field} className="stack stack-sm" data-section={field}>
                  <h4>{sectionNames[field]}</h4>
                  <ul className="review">
                    {entries.map((row, i) => (
                      <li className="review-row" key={i}>
                        <input
                          aria-label={`${sectionNames[field]}, line ${row.line}`}
                          value={row.text}
                          maxLength={120}
                          onChange={(e) => change(row, { text: e.target.value })}
                        />
                        <label className="check">
                          <input
                            type="checkbox"
                            checked={row.include}
                            onChange={(e) => change(row, { include: e.target.checked })}
                          />
                          Keep as a note
                        </label>
                      </li>
                    ))}
                  </ul>
                </section>
              )
            );
          })}
          <p className="fine">
            Skill names from the{" "}
            <a href="https://www.onetcenter.org/database.html" target="_blank" rel="noreferrer">
              O*NET 31.0 Database
            </a>{" "}
            (USDOL/ETA, CC BY 4.0), adapted. Everything here is your own report, not a check of your
            skills.
          </p>
        </>
      )}
      {error && (
        <p role="alert" className="notice error">
          {error}
        </p>
      )}
      {(busy || file || rows) && (
        <div className="row">
          {!!rows?.length && (
            <button
              type="button"
              className="button primary"
              disabled={!chosen.length}
              onClick={apply}
            >
              Add {chosen.length || ""} to my profile
            </button>
          )}
          <button type="button" className="button" onClick={reset}>
            {busy ? "Cancel" : rows ? "Discard this résumé" : "Remove file"}
          </button>
        </div>
      )}
    </div>
  );
}
