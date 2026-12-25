import { useMemo, type ReactNode } from "react";
import { getCareer } from "../../api/careers";
import type { CareerDetail } from "../../api/careerTypes";
import { careerContext, type CareerContext } from "../../api/preparation";
import { compareSkills, type Analysis } from "../../api/skillGaps";
import { Icon } from "../../components/Icon";
import { Marker } from "../../components/Marker";
import { Loading, Problem } from "../../components/Notice";
import { SourceNote } from "../../components/SourceNote";
import { useRemote } from "../../lib/remote";
import { standing } from "../../lib/standing";
import { count, educationName, gist, preparationLine, shortName } from "../../lib/text";
import { careerLink, planLink } from "../../router";
import { lineColour, MAX_COMPARE, useStore } from "../../state/store";
import { findSkill } from "../../state/draft";

interface Column {
  career: CareerDetail;
  gaps: Analysis;
  context: CareerContext | null;
}

export function ComparePage({ codes: requested }: { codes: string[] }) {
  const { profile, draft, exploration } = useStore();
  const codes = [...new Set(requested)].slice(0, MAX_COMPARE);
  const { skills } = profile;
  const key = useMemo(
    () => (codes.length > 1 ? codes.join() + JSON.stringify(skills) : null),
    [codes.join(), skills],
  );
  const { data, error, loading, retry } = useRemote<Column[]>(key, (signal) =>
    Promise.all(
      codes.map(async (code) => {
        const [detail, gaps, context] = await Promise.all([
          getCareer(code, signal),
          compareSkills(code, undefined, skills, signal),
          // Missing preparation data shouldn't block the rest of the comparison.
          careerContext(code, signal).catch(() => null),
        ]);
        return { career: detail.career, gaps, context };
      }),
    ),
  );
  if (codes.length < 2)
    return (
      <div className="page">
        <header className="page-head">
          <h1>Pick two or three careers</h1>
          <p>Tick “Compare” next to careers in your matches, then open them side by side.</p>
        </header>
        <a className="button primary" href="#results">
          Go to my matches
        </a>
      </div>
    );
  const matchFor = (code: string) =>
    exploration?.data?.suggestions.find((m) => m.occupation.occupation_id === code);

  /** The student's own order, so the same skill sits at the same height in every column. */
  const place = (r: { element_id: string; name: string }) => {
    const at = draft.skills.indexOf(
      findSkill(draft.skills, { name: r.name, canonical_element_id: r.element_id })!,
    );
    return at < 0 ? draft.skills.length : at;
  };
  const names = (rows: { element_id: string; name: string }[], limit = 5): ReactNode => (
    <>
      <ul className="compare-skills">
        {rows.slice(0, limit).map((r) => {
          const skill = findSkill(draft.skills, {
            name: r.name,
            canonical_element_id: r.element_id,
          });
          return (
            <li key={r.element_id}>
              <Marker status={skill?.possession ?? "unknown"} colour={lineColour(skill)} />
              {shortName(r.name)}
            </li>
          );
        })}
      </ul>
      {rows.length > limit && <p className="quiet">and {rows.length - limit} more</p>}
    </>
  );
  const rows: { title: string; show?: (columns: Column[]) => boolean; cell: (c: Column) => ReactNode }[] = [
    { title: "What the work is", cell: ({ career }) => <p>{career.description ? gist(career.description) : "Not described in this source."}</p> },
    {
      title: "Career family",
      show: (all) => all.every((c) => matchFor(c.career.occupation_id)),
      cell: ({ career }) => <p>{matchFor(career.occupation_id)?.family.title}</p>,
    },
    {
      title: "Typical preparation",
      cell: ({ career, context }) => {
        const match = matchFor(career.occupation_id);
        const top = context?.observations
          .filter((o) => o.kind === "Education" && Number(o.value) > 0)
          .sort((a, b) => Number(b.value) - Number(a.value))[0];
        return (
          <>
            {match && <p>{preparationLine(match.preparation)}</p>}
            {context?.zone && <p className={match ? "quiet" : ""}>{context.zone.education}</p>}
            {!match && !context?.zone && <p>Not reported</p>}
            {top && Number(top.value) >= 50 && !match && (
              <p className="quiet">{educationName(top.name)} is the most common answer.</p>
            )}
          </>
        );
      },
    },
    {
      title: "Your skills it uses",
      cell: ({ gaps }) => {
        const have = [
          ...standing(gaps).have.filter((r) => r.evidence.importance >= 2),
          ...gaps.technical.filter((t) => t.status === "has_skill"),
        ].sort((a, b) => place(a) - place(b));
        return have.length ? names(have, 8) : <p>None that you’ve told us about</p>;
      },
    },
    {
      title: "Skills you said not yet",
      show: (all) => all.some((c) => standing(c.gaps).next.length > 0),
      cell: ({ gaps }) => {
        const { next } = standing(gaps);
        return next.length ? names(next) : <p>None that matter much here</p>;
      },
    },
    {
      title: "Important skills you haven’t told us about",
      cell: ({ career, gaps }) => {
        const { ask } = standing(gaps);
        return ask.length ? (
          <>
            {names(ask, 4)}
            <p>
              <a href={careerLink(career.occupation_id, "skills")}>Tell us about these</a>
            </p>
          </>
        ) : (
          <p>None left</p>
        );
      },
    },
    {
      title: "Some of the tasks",
      show: (all) => all.some((c) => c.context?.observations.some((o) => o.kind === "Task")),
      cell: ({ context }) => (
        <ul className="bullets">
          {context?.observations
            .filter((o) => o.kind === "Task")
            .slice(0, 3)
            .map((o) => <li key={o.row}>{o.name}</li>)}
        </ul>
      ),
    },
  ];
  return (
    <div className="page">
      <a className="back always" href="#results">
        <Icon name="back" size={18} /> All matches
      </a>
      <header className="page-head">
        <h1>Side by side</h1>
        <p>{count(codes.length, "career")} compared with the profile you have now.</p>
      </header>
      {loading && <Loading>Collecting details for each career</Loading>}
      {error && (
        <Problem title="These careers couldn’t be compared" retry={retry}>
          {error}
        </Problem>
      )}
      {data && (
        <>
          <div className="compare-scroll" tabIndex={0} role="region" aria-label="Career comparison">
            <table className="compare" role="table" style={{ "--columns": data.length } as React.CSSProperties}>
              <thead>
                <tr role="row">
                  <td role="cell" />
                  {data.map(({ career }) => (
                    <th key={career.occupation_id} scope="col" role="columnheader">
                      <a href={careerLink(career.occupation_id)}>{career.title}</a>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows
                  .filter((row) => row.show?.(data) ?? true)
                  .map((row) => (
                    <tr key={row.title} role="row">
                      <th scope="row" role="rowheader">{row.title}</th>
                      {data.map((column) => (
                        <td key={column.career.occupation_id} role="cell">{row.cell(column)}</td>
                      ))}
                    </tr>
                  ))}
                <tr role="row">
                  <th scope="row" role="rowheader">
                    Next step
                  </th>
                  {data.map(({ career }) => (
                    <td key={career.occupation_id} role="cell">
                      <a className="button small" href={planLink(career.occupation_id)}>
                        Plan learning
                        <span className="sr-only"> for {career.title}</span>
                      </a>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>
          <SourceNote source={data[0].career.source} />
        </>
      )}
    </div>
  );
}
