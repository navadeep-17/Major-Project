import type { Trace } from "../../api/matches";
import { Disclosure } from "../../components/Disclosure";
import { count } from "../../lib/text";

/** Optional notes for fields we recognise. Anything else still shows under its own name. */
const notes: Record<string, string> = {
  gcn: "Graph network, from the career’s neighbours in O*NET",
  gmf: "Factor model, from shared patterns across careers",
  raw_gcn: "Graph network, before scaling",
  raw_gmf: "Factor model, before scaling",
  mean: "Mean learned output across careers",
  std: "Standard deviation across careers",
  scale: "Learned multiplier after standardizing",
  learned: "GCN and GMF together",
  size_correction: "Shrinks matches for careers with long lists",
  score: "Total used for ordering",
  reconstructed: "Total rebuilt from its parts",
};
const evidenceNotes: Record<string, string> = {
  skills: "Share of your skills this career lists. Rarer skills count more",
  importance: "How important O*NET rates those skills",
  knowledge: "Study areas you know or want to explore",
  direction: "Your interests, activities and goals",
};

interface LinkGroup {
  relation: string;
  count: number;
  examples: string[];
  score: number;
  attention: number;
}
const isLinks = (v: unknown): v is LinkGroup[] =>
  Array.isArray(v) && v.length > 0 && v.every((x) => x && Array.isArray(x.examples));

const label = (key: string) => {
  const text = key.replace(/_/g, " ");
  return /^(gcn|gmf|mlp)$/i.test(text) ? text.toUpperCase() : text[0].toUpperCase() + text.slice(1);
};
const show = (n: number) =>
  Number.isInteger(n) ? String(n) : Math.abs(n) >= 1e-4 ? n.toFixed(5) : n.toExponential(2);
const isNumbers = (v: unknown): v is number[] =>
  Array.isArray(v) && v.length > 0 && v.every((x) => typeof x === "number");
const isWeights = (v: unknown): v is Record<string, number> =>
  !!v &&
  typeof v === "object" &&
  !Array.isArray(v) &&
  Object.values(v).length > 0 &&
  Object.values(v).every((x) => typeof x === "number");

const isNames = (v: unknown): v is string[] =>
  Array.isArray(v) && v.length > 0 && v.every((x) => typeof x === "string");

/** Reads the trace by shape, not by model: named numbers, named weights and vectors. */
export function TraceView({ trace }: { trace: Trace }) {
  const entries = Object.entries(trace).filter(([key]) => key !== "occupation_id");
  const numbers = entries.filter((e): e is [string, number] => typeof e[1] === "number");
  const { features, weights, evidence, concepts } = trace;
  const products =
    isWeights(features) && isWeights(weights) && isWeights(evidence)
      ? Object.keys(evidence).filter((key) => key in features && key in weights)
      : [];
  // One attention weight per confirmed skill reads better with the skill's name beside it.
  const named = entries.filter(
    (e): e is [string, number[]] =>
      isNumbers(e[1]) && isNames(concepts) && e[1].length === concepts.length,
  );
  const vectors = entries.filter(
    (e): e is [string, number[]] => isNumbers(e[1]) && !named.some(([key]) => key === e[0]),
  );
  const groups = entries.filter(
    (e): e is [string, Record<string, number>] =>
      isWeights(e[1]) &&
      !(products.length && ["features", "weights", "evidence"].includes(e[0])),
  );
  return (
    <div className="trace">
      <Total trace={trace} />
      {products.length > 0 && (
        <Disclosure title="Direct evidence, one feature at a time" note={String(products.length)}>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="Direct evidence">
            <table className="numbers">
              <thead>
                <tr>
                  <th scope="col">Feature</th>
                  <th scope="col">Value</th>
                  <th scope="col">Weight</th>
                  <th scope="col">Adds</th>
                </tr>
              </thead>
              <tbody>
                {products.map((key) => (
                  <tr key={key}>
                    <th scope="row">
                      {label(key)}
                      {evidenceNotes[key] && <span className="fine"> {evidenceNotes[key]}</span>}
                    </th>
                    <td>{show((features as Record<string, number>)[key])}</td>
                    <td>{show((weights as Record<string, number>)[key])}</td>
                    <td>{show((evidence as Record<string, number>)[key])}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Disclosure>
      )}
      {isLinks(trace.links) && (
        <Disclosure
          title="O*NET links the graph network read"
          note={count(
            trace.links.reduce((all, g) => all + g.count, 0),
            "link",
          )}
        >
          <p className="fine">
            The network averages the links of each kind, then weighs the kinds by how well they fit
            your profile. The server rebuilt these averages from the links before showing them.
          </p>
          <div className="table-scroll" tabIndex={0} role="region" aria-label="O*NET links">
            <table className="numbers wide">
              <thead>
                <tr>
                  <th scope="col">Kind of link</th>
                  <th scope="col">Links</th>
                  <th scope="col">Fit with you</th>
                  <th scope="col">Attention</th>
                  <th scope="col">For example</th>
                </tr>
              </thead>
              <tbody>
                {trace.links.map((g) => (
                  <tr key={g.relation}>
                    <th scope="row">
                      {g.relation === "MAPS_TO_DWA"
                        ? "Has detailed task activity"
                        : label(g.relation.toLowerCase())}
                    </th>
                    <td>{g.count}</td>
                    <td>{show(g.score)}</td>
                    <td>{show(g.attention)}</td>
                    <td>{g.examples.map((name) => name.replace(/\.$/, "")).join("; ")}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Disclosure>
      )}
      {named.map(([key, values]) => (
        <Disclosure
          key={key}
          title={key === "pool" ? "Attention on each of your skills" : `${label(key)}, by skill`}
          note={count(values.length, "skill")}
        >
          <Bars rows={values.map((v, i) => [(concepts as string[])[i], v])} />
        </Disclosure>
      ))}
      {groups.map(([key, values]) => (
        <Disclosure
          key={key}
          title={key === "attention" ? "Attention on each kind of O*NET link" : label(key)}
          note={count(Object.keys(values).length, "value")}
        >
          <Bars
            rows={Object.entries(values).map(([k, v]) => [k.replace(/_/g, " ").toLowerCase(), v])}
          />
        </Disclosure>
      ))}
      {numbers.length > 0 && (
        <Disclosure title="Every single number" note={count(numbers.length, "value")}>
          <table className="numbers">
            <tbody>
              {numbers.map(([key, value]) => (
                <tr key={key}>
                  <th scope="row">
                    {label(key)}
                    {notes[key] && <span className="fine"> {notes[key]}</span>}
                  </th>
                  <td>{show(value)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Disclosure>
      )}
      {vectors.length > 0 && (
        <Disclosure title="Vectors inside the model" note={count(vectors.length, "vector")}>
          {vectors.map(([key, values]) => (
            <figure key={key} className="stack stack-sm">
              <figcaption>
                <strong>{label(key)}</strong>{" "}
                <span className="quiet">{count(values.length, "value")}</span>
              </figcaption>
              <Vector values={values} />
            </figure>
          ))}
        </Disclosure>
      )}
      <Disclosure title="Raw response">
        <pre tabIndex={0}>{JSON.stringify(trace, null, 2)}</pre>
      </Disclosure>
    </div>
  );
}

/** Learned branches plus direct evidence. Shown only when the parts really add up to the score. */
function Total({ trace }: { trace: Trace }) {
  const { gcn, gmf, evidence, score } = trace;
  if (typeof score !== "number") return null;
  const terms: [string, string, number][] = [];
  if (typeof gcn === "number") terms.push(["GCN", notes.gcn, gcn]);
  if (typeof gmf === "number") terms.push(["GMF", notes.gmf, gmf]);
  if (isWeights(evidence))
    for (const [key, value] of Object.entries(evidence))
      terms.push([`${label(key)} evidence`, evidenceNotes[key] ?? "", value]);
  const sum = terms.reduce((all, [, , value]) => all + value, 0);
  if (terms.length < 2 || Math.abs(sum - score) > 1e-3) return null;
  return (
    <Disclosure title="Every term in the sum" note={count(terms.length, "term")} open>
      <table className="numbers">
        <tbody>
          {terms.map(([name, note, value]) => (
            <tr key={name}>
              <th scope="row">
                {name}
                {note && <span className="fine"> {note}</span>}
              </th>
              <td>{show(value)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <th scope="row">Sum of these terms</th>
            <td>{show(sum)}</td>
          </tr>
        </tfoot>
      </table>
    </Disclosure>
  );
}

function Bars({ rows }: { rows: [string, number][] }) {
  const top = Math.max(...rows.map(([, v]) => Math.abs(v))) || 1;
  return (
    <ul className="bars">
      {rows.map(([key, value]) => (
        <li key={key}>
          <span>{key}</span>
          <span>{show(value)}</span>
          <i style={{ width: `${(Math.abs(value) / top) * 100}%` }} />
        </li>
      ))}
    </ul>
  );
}

function Vector({ values }: { values: number[] }) {
  const top = Math.max(...values.map(Math.abs)) || 1;
  return (
    <>
      <div className="vector" aria-hidden="true">
        {values.slice(0, 128).map((v, i) => (
          <span key={i} title={`${i}: ${show(v)}`}>
            <i
              data-negative={v < 0 || undefined}
              style={{ height: `${(Math.abs(v) / top) * 50}%` }}
            />
          </span>
        ))}
      </div>
      <p className="fine">
        Smallest {show(Math.min(...values))}, largest {show(Math.max(...values))}. All values are in
        the raw response below.
      </p>
    </>
  );
}
