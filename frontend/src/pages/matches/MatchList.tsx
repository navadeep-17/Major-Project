import type { Match } from "../../api/matches";
import { Marker } from "../../components/Marker";
import { reasonFor, skillReasons, type Line } from "../../lib/connections";
import { count, preparationLine, shortName } from "../../lib/text";
import { lineColour, MAX_COMPARE, useStore } from "../../state/store";

/** Careers as stops on the student's own skill lines. A dot means O*NET lists that skill for the
 *  career; a line passing through without a dot means it doesn't. */
export function MatchList({
  matches,
  lines,
  hidden,
  selected,
}: {
  matches: Match[];
  lines: Line[];
  hidden: number;
  selected?: string;
}) {
  const { picked, togglePick } = useStore();
  // The angled names need as much height as the longest one takes up.
  const longest = Math.max(0, ...lines.map((l) => shortName(l.skill.name).length));
  const width = {
    "--lines": lines.length,
    "--head": `${Math.min(7.75, 1.75 + longest * 0.33)}rem`,
  } as React.CSSProperties;
  return (
    <div className="match-map" style={width}>
      {lines.length > 0 && (
        <div className="line-heads" aria-hidden="true">
          {lines.map(({ skill, rare }) => (
            <span key={skill.id} style={{ "--line": lineColour(skill) } as React.CSSProperties}>
              <i data-rare={rare || undefined}>{shortName(skill.name)}</i>
            </span>
          ))}
        </div>
      )}
      {lines.length > 0 && (
        <ul className="line-key" aria-hidden="true">
          {lines.map(({ skill, rare }) => (
            <li key={skill.id}>
              <Marker status="has_skill" colour={lineColour(skill)} rare={rare} />
              {shortName(skill.name)}
            </li>
          ))}
        </ul>
      )}
      <ol className="match-list">
        {matches.map((match) => {
          const code = match.occupation.occupation_id;
          // Every skill, not only the ones there was room to draw.
          const used = [...new Set(skillReasons(match).map((r) => r.input_text))];
          const chosen = picked.includes(code);
          return (
            <li key={code} data-code={code} data-score={match.score} data-current={selected === code || undefined}>
              <div className="tracks" aria-hidden="true">
                {lines.map(({ skill, rare }) => (
                  <span
                    key={skill.id}
                    data-on={!!reasonFor(match, skill) || undefined}
                    data-rare={rare || undefined}
                    style={{ "--line": lineColour(skill) } as React.CSSProperties}
                  />
                ))}
              </div>
              <div className="match-row">
                <h3>
                  <a
                    href={`#results/${encodeURIComponent(code)}`}
                    aria-current={selected === code ? "true" : undefined}
                  >
                    {match.occupation.title}
                  </a>
                </h3>
                <p className="quiet">{match.family.title}</p>
                <p className="quiet">{preparationLine(match.preparation)}</p>
                <p className="sr-only">
                  {used.length
                    ? `Uses ${count(used.length, "of your skills", "of your skills")}: ${used.join(", ")}`
                    : "No direct link to your listed skills"}
                </p>
              </div>
              <label className="check compare-check">
                <input
                  type="checkbox"
                  checked={chosen}
                  disabled={!chosen && picked.length >= MAX_COMPARE}
                  onChange={() => togglePick(code)}
                />
                <span>
                  Compare<span className="sr-only"> {match.occupation.title}</span>
                </span>
              </label>
            </li>
          );
        })}
      </ol>
      {lines.length > 0 && (
        <p className="fine map-key">
          A dot means the career uses that skill.
          {lines.some((l) => l.rare) && " A double ring marks a skill few careers ask for."}
          {hidden > 0 && ` ${count(hidden, "more shared skill")} not drawn.`}
        </p>
      )}
    </div>
  );
}
