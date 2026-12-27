import { useState } from "react";
import { inspectMatches, type Match, type Matches, type Trace } from "../../api/matches";
import { Disclosure } from "../../components/Disclosure";
import { Icon } from "../../components/Icon";
import { Loading, Problem } from "../../components/Notice";
import { SourceNote } from "../../components/SourceNote";
import { useRemote } from "../../lib/remote";
import { useStore } from "../../state/store";
import { TraceView } from "./TraceView";

/** For reviewers. Reads whatever the current ranker reports instead of naming one method. */
export function InspectPage({ code }: { code?: string }) {
  const { exploration, stale } = useStore();
  const data = stale ? undefined : exploration?.data;
  return (
    <div className="page inspect">
      {data && (
        <a className="back always" href="#results">
          <Icon name="back" size={18} /> All matches
        </a>
      )}
      <header className="page-head">
        <h1>How matches are calculated</h1>
        <p>For teachers, reviewers and anyone curious. You don’t need this to use your matches.</p>
      </header>
      <div className="stack stack-lg">
        <section className="stack" aria-labelledby="plain-title">
          <h2 id="plain-title">In plain words</h2>
          <ol className="numbered">
            <li>
              <strong>Your confirmed skills are looked up in O*NET.</strong> A career gains more when
              it lists a skill, and more again when few other careers list it.
            </li>
            <li>
              <strong>Confirmed subjects, interests and goals can change the order.</strong> They
              never rule a career out. The same topic gets the same score whether you say “I know
              this” or “I want to learn this”. Explanations reflect your choice. Learning plans use
              your reported skills, selected objectives and preferences.
            </li>
            <li>
              <strong>A trained model adds patterns from similar careers.</strong> This can suggest a
              career even when no skill is listed for it directly.
            </li>
            <li>
              <strong>The three parts are added and sorted.</strong> The total only orders one list.
              It isn’t a percentage, a probability or a test of suitability, and it hasn’t been checked
              against what happened to real students.
            </li>
          </ol>
        </section>
        {data?.suggestions.length ? (
          <Inspection data={data} profile={exploration!.profile} code={code} />
        ) : (
          <div className="notice">
            <h2>See it with real numbers</h2>
            <p>
              Find matches first. Then this page shows each part of every score and the source
              records behind it.
            </p>
            <div className="row">
              <a className="button small" href={stale ? "#results" : "#profile"}>
                {stale ? "Update my matches" : "Build a profile"}
              </a>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Inspection({
  data,
  profile,
  code,
}: {
  data: Matches;
  profile: Parameters<typeof inspectMatches>[0];
  code?: string;
}) {
  const known = data.suggestions.some((m) => m.occupation.occupation_id === code);
  const [chosen, setChosen] = useState(
    known ? code! : data.suggestions[0].occupation.occupation_id,
  );
  const { data: traces, error, loading, retry } = useRemote("inspect", (signal) =>
    inspectMatches(profile, signal),
  );
  const match = data.suggestions.find((m) => m.occupation.occupation_id === chosen)!;
  const trace = traces?.find((t) => t.occupation_id === chosen);
  return (
    <>
      <section className="stack" aria-labelledby="numbers-title">
        <h2 id="numbers-title">With your numbers</h2>
        <label className="field career-choice">
          Career
          <select value={chosen} onChange={(e) => setChosen(e.target.value)}>
            {data.suggestions.map((m) => (
              <option key={m.occupation.occupation_id} value={m.occupation.occupation_id}>
                {m.rank}. {m.occupation.title}
              </option>
            ))}
          </select>
        </label>
        <Parts match={match} />
        {loading && <Loading>Recalculating every part of the score</Loading>}
        {error && (
          <Problem title="The full calculation didn’t load" retry={retry}>
            {error}
          </Problem>
        )}
        {traces && !trace && <p>The server didn’t return a calculation for this career.</p>}
        {trace && <Verified match={match} trace={trace} />}
        {trace && <TraceView key={chosen} trace={trace} />}
      </section>
      <Records match={match} />
      <section className="stack stack-sm" aria-labelledby="run-title">
        <h2 id="run-title">About this run</h2>
        <dl className="facts inline">
          <div>
            <dt>Method reported by the server</dt>
            <dd>{data.method}</dd>
          </div>
          <div>
            <dt>Careers compared</dt>
            <dd>{data.candidates}</dd>
          </div>
          <div>
            <dt>Concepts used</dt>
            <dd>{[...data.encoded, ...data.context_used].join("; ").replace(/\s*·\s*/g, ": ")}</dd>
          </div>
          <div>
            <dt>Model checkpoint</dt>
            <dd className="evidence-id">{data.checkpoint}</dd>
            {data.published === false && (
              <dd>Trained on this computer. Its order can differ slightly from the published one.</dd>
            )}
          </div>
          <div>
            <dt>Data generation</dt>
            <dd className="evidence-id">{data.generation}</dd>
          </div>
        </dl>
        <SourceNote source={data.source} />
      </section>
    </>
  );
}

const signed = (n: number) => (n < 0 ? "−" : "+") + " " + Math.abs(n).toFixed(4);

function Parts({ match }: { match: Match }) {
  const { skills, context, learned } = match.basis;
  return (
    <table className="numbers">
      <caption>Parts that add up to this score, in the ranker’s own units</caption>
      <tbody>
        <tr>
          <th scope="row">Direct links to your skills</th>
          <td>{skills.toFixed(4)}</td>
        </tr>
        <tr>
          <th scope="row">Study, interests and goals</th>
          <td>{signed(context)}</td>
        </tr>
        <tr>
          <th scope="row">Learned patterns</th>
          <td>{signed(learned)}</td>
        </tr>
      </tbody>
      <tfoot>
        <tr>
          <th scope="row">Score, used only for ordering</th>
          <td>{match.score.toFixed(4)}</td>
        </tr>
      </tfoot>
    </table>
  );
}

/** Compare the recalculated score with the one that ordered the list, when both are reported. */
function Verified({ match, trace }: { match: Match; trace: Trace }) {
  const values = [trace.score, trace.reconstructed].filter(
    (v): v is number => typeof v === "number",
  );
  if (!values.length) return null;
  const difference = Math.max(...values.map((v) => Math.abs(v - match.score)));
  return difference < 1e-3 ? (
    <p className="verified">
      <Icon name="check" size={18} /> The recalculated score agrees with the one used for your list
      (largest difference {difference.toExponential(1)}).
    </p>
  ) : (
    <p className="notice error">
      The recalculated score differs from the one used for your list by {difference.toFixed(4)}.
      Treat this breakdown with care.
    </p>
  );
}

function Records({ match }: { match: Match }) {
  return (
    <section className="stack" aria-labelledby="records-title">
      <h2 id="records-title">Source records behind the links</h2>
      {match.reasons.length ? (
        <div className="table-scroll" tabIndex={0} role="region" aria-label="Source records">
          <table className="numbers wide">
            <thead>
              <tr>
                <th scope="col">Concept</th>
                <th scope="col">Relationship</th>
                <th scope="col">Value</th>
                <th scope="col">Careers listing it</th>
                <th scope="col">Source</th>
              </tr>
            </thead>
            <tbody>
              {match.reasons.map((r) => (
                <tr key={r.node_uid + r.input_field}>
                  <th scope="row">
                    {r.node_name}
                    <span className="fine"> from your “{r.input_text}”</span>
                  </th>
                  <td>{r.relationship}</td>
                  <td>{r.value ?? "Listed"}{r.scale_id && ` (${r.scale_id})`}</td>
                  <td>{r.shared_by ?? "Not reported"}</td>
                  <td>
                    {r.source_file}, row {r.source_row}
                    {r.date && `, ${r.date}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>There are no direct records. This career was suggested by learned patterns alone.</p>
      )}
      <Disclosure title="What these records can’t show">
        <p>
          Learned patterns come from the training graph as a whole, so they can’t be traced to a
          single O*NET row. Attention weights and vectors describe the calculation. They don’t show
          cause.
        </p>
      </Disclosure>
    </section>
  );
}
