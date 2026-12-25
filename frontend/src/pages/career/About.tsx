import type { CareerDetail } from "../../api/careerTypes";
import type { CareerContext, Observation } from "../../api/preparation";
import { Disclosure } from "../../components/Disclosure";
import { Loading, Problem } from "../../components/Notice";
import { reading } from "../../lib/reading";
import type { Remote } from "../../lib/remote";
import { count, educationName, importanceWord, listNames } from "../../lib/text";
import { careerLink, planLink } from "../../router";

const byValue = (a: Observation, b: Observation) => Number(b.value) - Number(a.value);

export function About({
  career,
  context,
}: {
  career: CareerDetail;
  context: Remote<CareerContext>;
}) {
  const all = context.data?.observations ?? [];
  const tasks = all.filter((o) => o.kind === "Task");
  const knowledge = all.filter((o) => o.kind === "Knowledge" && Number(o.value) >= 3).sort(byValue);
  const education = all.filter((o) => o.kind === "Education" && Number(o.value) >= 1).sort(byValue);
  const zone = context.data?.zone;
  const interests = (career.career_interest_types ?? [])
    .filter((r) => r.scale_id === "OI" && r.value >= 4)
    .sort((a, b) => b.value - a.value)
    .slice(0, 3);
  const task = (o: Observation) => <li key={o.row}>{o.name}</li>;
  return (
    <div className="career-columns">
      <div className="stack stack-lg">
        <p className="lead">{career.description ?? "O*NET doesn’t describe this career yet."}</p>
        {context.loading && <Loading>Loading tasks and preparation</Loading>}
        {context.error && (
          <Problem title="Tasks and preparation didn’t load" retry={context.retry}>
            {context.error}
          </Problem>
        )}
        {tasks.length > 0 && (
          <section className="stack" aria-labelledby="tasks-title">
            <h2 id="tasks-title">What you’d do</h2>
            <ul className="tasks">{tasks.slice(0, 6).map(task)}</ul>
            {tasks.length > 6 && (
              <Disclosure title={`Show ${count(tasks.length - 6, "more task")}`}>
                <ul className="tasks">{tasks.slice(6).map(task)}</ul>
              </Disclosure>
            )}
          </section>
        )}
        {knowledge.length > 0 && (
          <section className="stack" aria-labelledby="knowledge-title">
            <h2 id="knowledge-title">What you’d need to know about</h2>
            <ul className="knowledge">
              {knowledge.map((o) => {
                const course = reading[o.name];
                return (
                  <li key={o.row}>
                    <strong>{o.name}</strong>{" "}
                    <span className="quiet">{importanceWord(Number(o.value))}</span>
                    {course && (
                      <p className="quiet">
                        Free course:{" "}
                        <a href={course.url} target="_blank" rel="noreferrer">
                          {course.title}, MIT OpenCourseWare
                        </a>
                        . {course.note}
                      </p>
                    )}
                  </li>
                );
              })}
            </ul>
          </section>
        )}
        {interests.length > 0 && (
          <section className="stack stack-sm" aria-labelledby="interests-title">
            <h2 id="interests-title">Interests linked to this work</h2>
            <p>O*NET links it with {listNames(interests.map((r) => r.name.toLowerCase()))} interests.</p>
            <ul className="bullets">
              {interests.map((r) => (
                <li key={r.element_id}>
                  <strong>{r.name}.</strong> {r.description}
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
      <aside className="stack stack-lg" aria-label="Preparation and next steps">
        <div className="next-steps stack">
          <h2>Where do you stand?</h2>
          <p>See which of its skills you have, and which you might build next.</p>
          <a className="button primary wide" href={careerLink(career.occupation_id, "skills")}>
            Compare my skills
          </a>
          <a className="button wide" href={planLink(career.occupation_id)}>
            Plan learning
          </a>
        </div>
        {(zone || education.length > 0) && (
          <section className="stack" aria-labelledby="preparation-title">
            <h2 id="preparation-title">Typical preparation</h2>
            {zone && (
              <dl className="facts">
                <div>
                  <dt>Education</dt>
                  <dd>{zone.education}</dd>
                </div>
                <div>
                  <dt>Training</dt>
                  <dd>{zone.training}</dd>
                </div>
                <div>
                  <dt>Experience</dt>
                  <dd>{zone.experience}</dd>
                </div>
              </dl>
            )}
            {education.length > 0 && (
              <figure className="shares">
                <figcaption>
                  Education level US respondents said is needed
                </figcaption>
                <ul>
                  {education.map((o) => (
                    <li key={o.row}>
                      <span>{educationName(o.name)}</span>
                      <span>{Math.round(Number(o.value))}%</span>
                      <i style={{ width: `${o.value}%` }} />
                    </li>
                  ))}
                </ul>
                {education.reduce((sum, o) => sum + Number(o.value), 0) < 95 && (
                  <p className="fine">
                    O*NET withholds some answers here, so these don’t add up to 100% and a common
                    answer may be missing.
                  </p>
                )}
              </figure>
            )}
            <p className="fine">
              This describes groups of US jobs. Matching some skills doesn’t mean you qualify, so
              check education and licensing rules where you plan to work.
            </p>
          </section>
        )}
        {!!context.data?.related.length && (
          <section className="stack stack-sm" aria-labelledby="related-title">
            <h2 id="related-title">Similar careers</h2>
            <ul className="stack stack-sm">
              {context.data.related.map((r) => (
                <li key={r.code}>
                  <a href={careerLink(r.code)}>{r.name}</a>
                </li>
              ))}
            </ul>
          </section>
        )}
      </aside>
    </div>
  );
}
