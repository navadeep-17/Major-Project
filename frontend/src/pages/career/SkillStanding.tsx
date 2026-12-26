import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import type { CareerDetail } from "../../api/careerTypes";
import { compareSkills, type Analysis, type Comparison, type Technical } from "../../api/skillGaps";
import { findSkills, isExact, type Concept } from "../../api/concepts";
import type { SkillPossession } from "../../api/types";
import { Disclosure } from "../../components/Disclosure";
import { answerWords, Marker, statusWords } from "../../components/Marker";
import { Loading, Problem } from "../../components/Notice";
import { useRemote } from "../../lib/remote";
import { demandNote, orderTools, standing } from "../../lib/standing";
import { count, importanceWord, listNames, nameKey, shortName } from "../../lib/text";
import { planLink } from "../../router";
import { findSkill, MAX_SKILLS } from "../../state/draft";
import { lineColour, useStore } from "../../state/store";

/** How many open questions, and how many tools, to show before asking for more. */
const FIRST = 5;
const SHOWN = 15;

/** Where the student stands against one career, written as things they can do about it. */
export function SkillStanding({
  career,
  generation,
}: {
  career: CareerDetail;
  generation: string;
}) {
  const { profile, exploration, stale } = useStore();
  const { skills } = profile;
  const code = career.occupation_id;
  const key = useMemo(() => code + JSON.stringify(skills), [code, skills]);
  const { data, error, loading, retry } = useRemote(
    key,
    (signal) => compareSkills(code, generation, skills, signal),
    true,
  );
  const near = useRef<string | undefined>(undefined);
  // An answered skill moves to another group and takes its buttons with it. Go on with the next one.
  useEffect(() => {
    const id = near.current;
    near.current = undefined;
    if (!id || document.activeElement !== document.body) return;
    const next = document.querySelector<HTMLElement>(
      `.standing [data-id="${CSS.escape(id)}"] .answers button`,
    );
    (next ?? document.getElementById("standing-title"))?.focus();
  }, [data]);
  if (error)
    return (
      <Problem title="Your skills couldn’t be compared" retry={retry}>
        {error}
      </Problem>
    );
  if (!data) return <Loading>Comparing your skills with this career</Loading>;
  return (
    <div
      aria-busy={loading}
      className="stack stack-lg standing"
      onClick={(event) => {
        const row = (event.target as Element).closest(".answers")?.closest("li");
        const next = row?.nextElementSibling ?? row?.previousElementSibling;
        if (row) near.current = next instanceof HTMLElement ? next.dataset.id : row.dataset.id;
      }}
    >
      <Summary data={data} />
      {exploration && stale && (
        <p className="notice" role="status">
          <span>
            You’ve changed your profile, so your matches may look different now.{" "}
            <a href="#results">Update my matches</a>
          </span>
        </p>
      )}
      <Groups data={data} career={career} />
    </div>
  );
}

function Summary({ data }: { data: Analysis }) {
  const { draft } = useStore();
  const { important } = standing(data);
  const total = (status: SkillPossession) => important.filter((r) => r.status === status).length;
  if (data.status === "insufficient_evidence")
    return (
      <p>
        O*NET doesn’t rate which skills matter most for this career, so there’s nothing to compare
        yet. {data.technical.length > 0 && "You can still look at the tools people use below."}
      </p>
    );
  return (
    <section className="stack" aria-labelledby="standing-title">
      <h2 id="standing-title" tabIndex={-1}>
        {important.length
          ? `${count(important.length, "skill matters", "skills matter")} most in this work`
          : "No skill is rated important for this work"}
      </h2>
      <ol className="stops" aria-label="Important skills, most important first">
        {important.map((row) => {
          const skill = findSkill(draft.skills, {
            name: row.name,
            canonical_element_id: row.element_id,
          });
          return (
            <li key={row.element_id} data-status={row.status} title={row.name}>
              <Marker status={row.status} colour={lineColour(skill)} />
              <span className="sr-only">
                {row.name}: {answerWords(row)}
              </span>
            </li>
          );
        })}
      </ol>
      <dl className="tally">
        {(["has_skill", "does_not_have_skill", "unknown"] as const).map((status) => (
          <div key={status} data-status={status}>
            <dt>
              <Marker status={status} />
              {statusWords[status]}
            </dt>
            <dd>{total(status)}</dd>
          </div>
        ))}
      </dl>
      <p className="quiet">
        Based on your own answers and O*NET’s importance ratings. A skill you haven’t mentioned is
        not counted as missing.
      </p>
    </section>
  );
}

function Groups({ data, career }: { data: Analysis; career: CareerDetail }) {
  const { have, next, laterNo, ask, askMinor } = standing(data);
  const tools = orderTools(data, career);
  return (
    <>
      {next.length > 0 && (
        <Group
          title="Build these next"
          note="You said not yet, and they’re important here. Most important first."
          action={
            <a className="button primary" href={planLink(career.occupation_id)}>
              Plan how to learn {next.length === 1 ? "it" : "them"}
            </a>
          }
        >
          {next.map((row) => (
            <Row key={row.element_id} row={row} answerable />
          ))}
        </Group>
      )}
      {ask.length > 0 && (
        <Group
          title="Tell us about these"
          note="They’re important here, and you haven’t answered or weren’t sure. Answer the ones you know."
          action={
            ask.length > FIRST && (
              <Disclosure title={`Show ${count(ask.length - FIRST, "more important skill")}`} className="more">
                <ul className="standing-list">
                  {ask.slice(FIRST).map((row) => (
                    <Row key={row.element_id} row={row} answerable />
                  ))}
                </ul>
              </Disclosure>
            )
          }
        >
          {ask.slice(0, FIRST).map((row) => (
            <Row key={row.element_id} row={row} answerable />
          ))}
        </Group>
      )}
      {have.length > 0 && (
        <Group
          title="You already have these"
          note="Think of a class, project or activity where you used each one. You’ll need examples when you apply."
        >
          {have.map((row) => (
            <Row key={row.element_id} row={row} />
          ))}
        </Group>
      )}
      {data.status !== "insufficient_evidence" && !next.length && !have.length && (
        <p>
          None of your answers match a rated skill for this career yet. Answer a few above, or{" "}
          <a href="#profile">add skills to your profile</a>.
        </p>
      )}
      <div>
        {laterNo.length > 0 && (
          <Disclosure
            title="Not yet, and less important here"
            note={count(laterNo.length, "skill")}
          >
            <ul className="standing-list">
              {laterNo.map((row) => (
                <Row key={row.element_id} row={row} answerable />
              ))}
            </ul>
          </Disclosure>
        )}
        {askMinor.length > 0 && (
          <Disclosure title="Skills that matter less here" note={count(askMinor.length, "skill")}>
            <ul className="standing-list">
              {askMinor.map((row) => (
                <Row key={row.element_id} row={row} answerable />
              ))}
            </ul>
          </Disclosure>
        )}
        {tools.length > 0 && (
          <Disclosure title="Tools people use in this work" note={count(tools.length, "example")} className="tools">
            <p className="quiet">
              Examples from US workplaces, not requirements. O*NET doesn’t rate how important each
              one is.
            </p>
            <Tools tools={tools} career={career} />
          </Disclosure>
        )}
        {data.comparisons.length > 0 && (
          <Disclosure title="Where these ratings come from" note={count(data.comparisons.length, "record")}>
            <div className="table-scroll" tabIndex={0} role="region" aria-label="Rating records">
              <table className="numbers wide">
                <thead>
                  <tr>
                    <th scope="col">Skill</th>
                    <th scope="col">Importance, 1 to 5</th>
                    <th scope="col">O*NET record</th>
                  </tr>
                </thead>
                <tbody>
                  {[...data.comparisons]
                    .sort((a, b) => b.evidence.importance - a.evidence.importance)
                    .map((row) => (
                      <tr key={row.element_id}>
                        <th scope="row">{row.name}</th>
                        <td>{row.evidence.importance}</td>
                        <td>
                          {row.evidence.source_file}, row {row.evidence.source_row},{" "}
                          {row.evidence.date}
                        </td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          </Disclosure>
        )}
        {data.outside_evidence.length > 0 && (
          <Disclosure title="Your other skills" note={count(data.outside_evidence.length, "skill")}>
            <p>
              O*NET doesn’t list {listNames(data.outside_evidence.map(shortName))} for this career.
              That doesn’t make {data.outside_evidence.length === 1 ? "it" : "them"} any less useful.
            </p>
          </Disclosure>
        )}
        {data.unresolved.length > 0 && (
          <Disclosure title="Skills we couldn’t compare" open>
            <ul className="bullets">
              {data.unresolved.map((row) => (
                <li key={row.input}>
                  <strong>{row.input}</strong>{" "}
                  {row.candidates.length
                    ? `could mean ${row.candidates.map((c) => c.name).join(" or ")}.`
                    : "isn’t on the O*NET skills list."}
                </li>
              ))}
            </ul>
            <p>
              <a href="#profile">Fix these in my profile</a>
            </p>
          </Disclosure>
        )}
      </div>
    </>
  );
}

function Tools({ tools, career }: { tools: Technical[]; career: CareerDetail }) {
  const [filter, setFilter] = useState("");
  const found = tools.filter((t) => t.name.toLowerCase().includes(filter.trim().toLowerCase()));
  return (
    <>
      {tools.length > SHOWN && (
        <label className="field narrow">
          Find a tool
          <input type="search" value={filter} onChange={(e) => setFilter(e.target.value)} />
        </label>
      )}
      <ul className="standing-list">
        {found.slice(0, SHOWN).map((row) => (
          <Row key={row.element_id} row={row} note={demandNote(row, career)} answerable />
        ))}
      </ul>
      <p className="quiet" role="status">
        {found.length
          ? found.length > SHOWN && `Showing ${SHOWN} of ${found.length}. Search to find another.`
          : "No tool with that name is listed for this career."}
      </p>
    </>
  );
}

function Group({
  title,
  note,
  action,
  children,
}: {
  title: string;
  note: string;
  action?: ReactNode;
  children: ReactNode;
}) {
  return (
    <section className="stack">
      <div>
        <h2>{title}</h2>
        <p className="quiet">{note}</p>
      </div>
      <ul className="standing-list">{children}</ul>
      {action && <div>{action}</div>}
    </section>
  );
}

function Row({
  row,
  answerable = false,
  note = "",
}: {
  row: Comparison | Technical;
  answerable?: boolean;
  note?: string;
}) {
  const { draft, putSkill, removeSkill } = useStore();
  const [full, setFull] = useState(false);
  const skill = findSkill(draft.skills, { name: row.name, canonical_element_id: row.element_id });
  const rated = "importance" in row.evidence ? row.evidence : null;
  function answer(possession: SkillPossession) {
    const kept = putSkill({
      name: row.name,
      canonical_element_id: row.element_id,
      possession,
      proficiency: "unknown",
      source: "self_reported",
    });
    setFull(!kept);
    if (!kept || row.basis !== "conflicting_reports") return;
    // The other answer sits under another name for the same tool. This one replaces it.
    for (const other of draft.skills.filter((s) => !s.canonical_element_id && s !== skill))
      findSkills(other.name, AbortSignal.timeout(30_000))
        .then((found) => {
          // O*NET lists some tools twice, with one name and two ids.
          const same = (c: Concept) =>
            c.element_id === row.element_id || nameKey(c.name) === nameKey(row.name);
          if (found.some((c) => isExact(c) && same(c))) removeSkill(other);
        })
        .catch(() => {});
  }
  return (
    <li data-status={row.status} data-id={row.element_id}>
      <Marker status={row.status} colour={lineColour(skill)} />
      <div>
        <p>
          <strong title={row.name}>{shortName(row.name)}</strong>{" "}
          <span className="quiet">
            {rated ? importanceWord(rated.importance) : note}
          </span>
        </p>
        <p className="quiet">
          {"description" in row && row.description}
          {!rated && "category" in row.evidence && row.evidence.category}
        </p>
        {row.status === "unknown" && row.basis === "self_reported" && (
          <p className="fine">You said you’re not sure.</p>
        )}
        {row.basis === "conflicting_reports" && (
          <p className="conflict">
            Your profile has two different answers for this. Choose the right one.
          </p>
        )}
        {full && (
          <p role="alert" className="conflict">
            Your list is full at {MAX_SKILLS} skills.{" "}
            <a href="#profile">Remove one</a>, then answer this.
          </p>
        )}
        {skill?.source === "resume_self_reported" && (
          <p className="fine">You confirmed this from your résumé.</p>
        )}
      </div>
      {answerable && (
        <div className="answers" role="group" aria-label={`Do you have ${row.name}?`}>
          {row.status !== "has_skill" && (
            <button type="button" className="button small" onClick={() => answer("has_skill")}>
              I have this
            </button>
          )}
          {row.status !== "does_not_have_skill" && (
            <button
              type="button"
              className="button small"
              onClick={() => answer("does_not_have_skill")}
            >
              Not yet
            </button>
          )}
        </div>
      )}
    </li>
  );
}
