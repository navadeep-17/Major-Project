import { useContext } from "react";
import { isDistinctive, type Match, type Matches, type Reason } from "../../api/matches";
import type { StudentProfile } from "../../api/types";
import { Basis } from "../../components/Basis";
import { Disclosure } from "../../components/Disclosure";
import { EvidenceSearch } from "../../components/EvidenceSearch";
import { Explanation } from "../../components/Explanation";
import { Marker } from "../../components/Marker";
import { Save } from "../../components/Save";
import { contextReasons, countedReasons, skillReasons } from "../../lib/connections";
import { count, importanceWord, nameKey, preparationLine, shortName } from "../../lib/text";
import { careerLink, planLink } from "../../router";
import { AccountContext } from "../../state/account";
import { lineColour, useStore } from "../../state/store";
import { roleLabel } from "../profile/ContextPicker";

export function MatchDetail({
  match,
  data,
  profile,
  heading,
}: {
  match: Match;
  data: Matches;
  profile: StudentProfile;
  heading: React.RefObject<HTMLHeadingElement | null>;
}) {
  const { draft } = useStore();
  const { session } = useContext(AccountContext);
  const { occupation } = match;
  const code = occupation.occupation_id;
  const reasons = [...skillReasons(match)].sort(
    (a, b) => (a.shared_by ?? Infinity) - (b.shared_by ?? Infinity),
  );
  const rare = reasons.filter((r) => isDistinctive(r, data.candidates));
  const shared = reasons.filter((r) => !rare.includes(r));
  const colour = (r: Reason) =>
    lineColour(draft.skills.find((s) => nameKey(s.name) === nameKey(r.input_text)));
  const strength = (r: Reason) =>
    r.value === null ? "Tool used in this work" : `${importanceWord(r.value)} here`;
  const context = contextReasons(match);
  const records = countedReasons(match.reasons, match.basis.context);
  const request = { profile, generation: data.generation, strategy: data.strategy };
  return (
    <article className="stack" aria-labelledby="match-title">
      <header className="stack stack-sm">
        <h2 id="match-title" ref={heading} tabIndex={-1}>
          {occupation.title}
        </h2>
        <p className="quiet">
          {match.family.title}. {preparationLine(match.preparation)}.
        </p>
      </header>
      {occupation.description && <p>{occupation.description}</p>}
      <div className="row actions">
        <a className="button primary" href={careerLink(code, "skills")}>
          Compare my skills
        </a>
        <a className="button" href={planLink(code)}>
          Plan learning
        </a>
        <a className="button" href={careerLink(code)}>
          View career
        </a>
      </div>
      <section aria-labelledby="links-title">
        <h3 id="links-title">Where your skills show up</h3>
        {!reasons.length && (
          <p>
            None of your skills are listed for this career directly. It’s here because careers like
            it use them, so treat it as a looser idea.
          </p>
        )}
        {rare.length > 0 && (
          <>
            <p className="quiet">These stand out. Few careers ask for them.</p>
            <ul className="links">
              {rare.map((r) => (
                <li key={r.node_uid} data-rare>
                  <Marker status="has_skill" colour={colour(r)} rare />
                  <p>
                    <strong title={r.node_name}>{shortName(r.node_name)}</strong>{" "}
                    <span className="quiet">
                      {strength(r)}. Listed by {count(r.shared_by!, "career")} of{" "}
                      {data.candidates.toLocaleString("en-IN")}.
                    </span>
                  </p>
                </li>
              ))}
            </ul>
          </>
        )}
        {shared.length > 0 && (
          <>
            <p className="quiet">
              {rare.length ? "You also bring skills that many careers share." : "Many careers share these."}
            </p>
            <ul className="links shared">
              {shared.map((r) => (
                <li key={r.node_uid}>
                  <Marker status="has_skill" colour={colour(r)} />
                  <p>
                    <strong title={r.node_name}>{shortName(r.node_name)}</strong>{" "}
                    <span className="quiet">{strength(r)}</span>
                  </p>
                </li>
              ))}
            </ul>
          </>
        )}
        {context.length > 0 && (
          <>
            <p className="quiet">It also fits what you told us about yourself.</p>
            <ul className="context-links">
              {context.map((r) => (
                <li key={r.input_field + r.node_uid}>
                  <span className="quiet">{roleLabel(r.input_field)}</span>{" "}
                  {r.node_name.replace(/\.$/, "")}
                </li>
              ))}
            </ul>
          </>
        )}
      </section>
      <Basis basis={match.basis} />
      {session?.storage && (
        <div className="row">
          <Save
            key={"r" + code}
            path="recommendation"
            label="Save this match"
            body={{ ...request, occupation_id: code }}
          />
          <Save
            key={"b" + code}
            path="bookmark"
            label="Bookmark career"
            body={{ occupation_id: code }}
          />
        </div>
      )}
      <div>
        <Disclosure title="Read why this career came up">
          <Explanation {...request} occupationId={code} />
        </Disclosure>
        <Disclosure title="Check the source records" note={count(records.length, "record")}>
          {records.length ? (
            <ul className="records">
              {records.map((r) => (
                <li key={r.node_uid + r.input_field}>
                  <strong>{r.node_name}</strong>
                  <span className="quiet">
                    {r.source_file}, row {r.source_row}
                    {r.date && `, updated ${r.date}`}
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            <p>There are no direct records for this match.</p>
          )}
        </Disclosure>
        <Disclosure title="Search what O*NET says about this work">
          <EvidenceSearch occupationId={code} />
        </Disclosure>
      </div>
      <p className="fine">
        O*NET code {code}. Reviewing this project?{" "}
        <a href={`#inspect/${encodeURIComponent(code)}`}>See the calculation behind this match</a>.
      </p>
    </article>
  );
}
