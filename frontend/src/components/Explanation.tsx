import { useState } from "react";
import {
  explainLocally,
  ExplanationUnavailable,
  type Claim,
  type Explanation as Result,
  type ExplanationInput,
  type Section,
} from "../api/explanations";
import { useRemote } from "../lib/remote";
import { GeminiRequest } from "./GeminiRequest";
import { Narrative } from "./Narrative";
import { Loading, Problem } from "./Notice";

const sections: [Section, string][] = [
  ["skills", "What you bring to this work"],
  ["interests", "Your study and interests"],
  ["tasks", "Tasks to picture yourself doing"],
  ["preparation", "Typical preparation"],
  ["next_checks", "Worth thinking about next"],
];

/** Why this career came up, one checkable statement at a time. Opens with an explanation this
 *  server writes from its own O*NET copy. Gemini is an extra that needs consent, appears above it
 *  and never replaces it. */
export function Explanation(input: ExplanationInput) {
  const [gemini, setGemini] = useState<Result | null>(null);
  const [off, setOff] = useState(false);
  const { data, error, loading, retry } = useRemote("explanation", async (signal) => {
    try {
      return await explainLocally(input, signal);
    } catch (issue) {
      if (!(issue instanceof ExplanationUnavailable)) throw issue;
      setOff(true);
      return null;
    }
  });
  const shown = gemini ?? data;
  return (
    <div className="stack explanation">
      {loading && <Loading>Putting the reasons together</Loading>}
      {error && (
        <Problem title="The explanation didn’t load" retry={retry}>
          {error} Your matches aren’t affected.
        </Problem>
      )}
      {off && !shown && (
        <div role="status" className="notice">
          <h3>Written explanations are switched off here</h3>
          <p>
            Your matches don’t depend on them. “Check the source records” shows the same facts.
          </p>
        </div>
      )}
      {gemini && <Narrative result={gemini} />}
      {shown && <Reasons result={shown} />}
      {!loading && !gemini && (
        <GeminiRequest input={input} claims={data?.claims ?? []} onResult={setGemini} />
      )}
    </div>
  );
}

function Reasons({ result }: { result: Result }) {
  const { claims, summary = [] } = result;
  const placed = new Set(sections.map(([id]) => id));
  // The overview repeats the description at the top of the page, so it isn't shown twice.
  const loose = claims.filter((c) => !c.section || (!placed.has(c.section) && c.section !== "overview"));
  return (
    <div aria-live="polite" className="stack">
      {result.mode === "gemini" && <h4>Straight from the records</h4>}
      {summary.map((line) => (
        <p key={line.text}>{line.text}</p>
      ))}
      {sections.map(([id, title]) => (
        <Claims key={id} title={title} claims={claims.filter((c) => c.section === id)} />
      ))}
      <Claims title="Reasons" claims={loose} />
      <p className="fine">
        {result.mode === "gemini" ? "Every statement from the records" : "Every statement"} comes
        from an O*NET record or your own answers. None of it decides whether a career suits you, and
        skills you haven’t mentioned stay unknown.
      </p>
    </div>
  );
}

function Claims({ title, claims }: { title: string; claims: Claim[] }) {
  if (!claims.length) return null;
  return (
    <section className="stack stack-sm">
      <h4>{title}</h4>
      <ul className="claims">
        {claims.map((claim, i) => (
          <li key={i} data-kind={claim.kind}>
            <p>{claim.text}</p>
            <Citation claim={claim} />
          </li>
        ))}
      </ul>
    </section>
  );
}

function Citation({ claim: { citation, reference } }: { claim: Claim }) {
  const refs = reference ? [reference] : citation.references;
  return (
    <details>
      <summary>Source</summary>
      <ul className="records">
        {refs.map((ref, i) => (
          <li key={i} className="quiet">
            {ref.source_file}, {ref.source_field}
            {ref.source_row !== null && `, row ${ref.source_row}`}
            {ref.date && `, ${ref.date}`}
          </li>
        ))}
      </ul>
      <p className="fine">{citation.excerpt}</p>
      <p className="fine evidence-id">{citation.evidence_id}</p>
    </details>
  );
}
