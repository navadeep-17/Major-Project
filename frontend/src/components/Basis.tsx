import type { Match } from "../api/matches";

const parts = [
  ["skills", "Your skills"],
  ["context", "Your study and interests"],
  ["learned", "Patterns from similar careers"],
] as const;

/** What put a career on the list, as proportions of one bar. No number is shown, because the
 *  units belong to the ranker and mean nothing about the student. */
export function Basis({ basis }: { basis: Match["basis"] }) {
  const total = parts.reduce((sum, [key]) => sum + Math.max(0, basis[key]), 0);
  const shown = parts.filter(([key]) => total > 0 && basis[key] / total > 0.004);
  if (!shown.length) return null;
  const [first, second] = [...shown].sort((a, b) => basis[b[0]] - basis[a[0]]);
  // "Mostly" has to mean it. Below that, name the two largest parts.
  const lead =
    !second || basis[first[0]] / total >= 0.6
      ? `Mostly ${first[1].toLowerCase()}.`
      : `A mix, led by ${first[1].toLowerCase()} and ${second[1].toLowerCase()}.`;
  return (
    <figure className="basis">
      <figcaption>
        <h3>What this match is based on</h3>
        <p className="quiet">
          {lead} This shows where the match came from. It isn’t a score of how well you’d do.
        </p>
      </figcaption>
      <div className="basis-bar" aria-hidden="true">
        {shown.map(([key]) => (
          <span key={key} data-part={key} style={{ flexGrow: basis[key] / total }} />
        ))}
      </div>
      <ul className="basis-key">
        {shown.map(([key, label]) => (
          <li key={key}>
            <span data-part={key} aria-hidden="true" />
            {label}
          </li>
        ))}
      </ul>
      {basis.learned < 0 && (
        <p className="quiet">Patterns from similar careers moved it down the list slightly.</p>
      )}
    </figure>
  );
}
