import { useEffect, useRef, useState } from "react";
import {
  retrieveEvidence,
  type EvidenceResponse,
  type EvidenceTopic,
} from "../api/evidence";
import { count } from "../lib/text";
import { Loading } from "./Notice";

const topics: [EvidenceTopic, string][] = [
  ["overview", "Overview"],
  ["tasks", "Tasks"],
  ["skills", "Skills"],
  ["knowledge", "Knowledge areas"],
  ["software", "Software and tools"],
  ["activities", "Work activities"],
  ["detailed", "Detailed activities"],
  ["interests", "Interests"],
  ["preparation", "Typical preparation"],
];

/** Find O*NET passages about one career. Searching never changes a match. */
export function EvidenceSearch({ occupationId }: { occupationId: string }) {
  const [topic, setTopic] = useState<EvidenceTopic>("overview");
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<EvidenceResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  function reset() {
    active.current?.abort();
    setLoading(false);
    setResult(null);
    setError("");
  }
  async function lookup() {
    reset();
    const controller = new AbortController();
    active.current = controller;
    setLoading(true);
    try {
      const response = await retrieveEvidence(occupationId, topic, query, controller.signal);
      if (!controller.signal.aborted) setResult(response);
    } catch (issue) {
      if (!controller.signal.aborted)
        setError(
          issue instanceof TypeError
            ? "We can’t reach the source text right now."
            : issue instanceof Error
              ? issue.message
              : "Source passages aren’t available.",
        );
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  return (
    <form
      className="stack evidence"
      onSubmit={(event) => {
        event.preventDefault();
        if (!loading) void lookup();
      }}
    >
      <div className="evidence-form">
        <label className="field">
          Topic
          <select
            value={topic}
            onChange={(e) => {
              reset();
              setTopic(e.target.value as EvidenceTopic);
            }}
          >
            {topics.map(([id, label]) => (
              <option key={id} value={id}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="field">
          Words to look for
          <input
            value={query}
            maxLength={120}
            placeholder="Optional"
            onChange={(e) => {
              reset();
              setQuery(e.target.value);
            }}
          />
        </label>
        <button className="button" type="submit" aria-disabled={loading}>
          Find passages
        </button>
      </div>
      <p className="fine">
        Searches O*NET text about this career. Leave personal details out of the search box.
      </p>
      {loading && <Loading>Searching the source text</Loading>}
      {error && (
        <p role="alert" className="notice error">
          {error} Your matches aren’t affected.
        </p>
      )}
      {result && (
        <div aria-live="polite" className="stack">
          {!result.passages.length && (
            <p>{result.message || "Nothing was found. Try another topic."}</p>
          )}
          {result.passages.map((passage) => (
            <blockquote key={passage.evidence_id} className="passage">
              <Excerpt text={passage.excerpt} highlight={passage.highlight} />
              <details>
                <summary>{count(passage.references.length, "source record")}</summary>
                <ul className="records">
                  {passage.references.map((ref, i) => (
                    <li key={i}>
                      <span className="quiet">
                        {ref.source_file}
                        {ref.source_row !== null && `, row ${ref.source_row}`}, {ref.source_field}
                        {ref.scale_id && `, ${ref.scale_id} ${ref.value}, observed ${ref.date}`}
                      </span>
                    </li>
                  ))}
                </ul>
                <p className="fine">
                  Text similarity {passage.similarity.toFixed(3)}. This compares wording with your
                  search and says nothing about how well the career suits you.
                </p>
                <p className="fine evidence-id">{passage.evidence_id}</p>
              </details>
            </blockquote>
          ))}
          {result.passages.length > 0 && (
            <p className="fine">
              {result.attribution} Retrieved {result.source.retrieved_at}.{" "}
              <a href={result.source.source_url} target="_blank" rel="noreferrer">
                Source archive
              </a>
              ,{" "}
              <a href={result.source.license_url} target="_blank" rel="noreferrer">
                licence
              </a>
              . United States data. Entry rules in India have not been checked.
            </p>
          )}
        </div>
      )}
    </form>
  );
}

/** Passages join several statements with "; ". One line each is easier to scan. */
function Excerpt({ text, highlight }: { text: string; highlight?: string | null }) {
  const statements = text.split(/(?<=\.); /);
  const line = (part: string) =>
    highlight && part.includes(highlight) ? <mark>{part}</mark> : part;
  if (statements.length === 1) return <p>{line(text)}</p>;
  return (
    <ul className="bullets">
      {statements.map((part) => (
        <li key={part}>{line(part)}</li>
      ))}
    </ul>
  );
}
