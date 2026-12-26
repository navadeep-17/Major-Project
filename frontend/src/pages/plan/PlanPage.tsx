import { useEffect, useMemo, useRef, useState } from "react";
import { createPlan, MAX_GOALS, type Roadmap } from "../../api/roadmap";
import { compareSkills, type Analysis } from "../../api/skillGaps";
import type { StudentSkill } from "../../api/types";
import { CareerHead } from "../../components/CareerHead";
import { Loading, Problem } from "../../components/Notice";
import { Save } from "../../components/Save";
import { SourceNote } from "../../components/SourceNote";
import { useRemote } from "../../lib/remote";
import { careerLink, planLink } from "../../router";
import { useStore } from "../../state/store";
import { GoalPicker } from "./GoalPicker";
import { PlanRoute } from "./PlanRoute";

export function PlanIndex() {
  const { exploration, stale, plan, profile } = useStore();
  const matches = stale ? undefined : exploration?.data?.suggestions;
  // A change of skills undoes the route, so there is nothing to go back to.
  const last = plan.current;
  const kept = last?.result && last.skills === JSON.stringify(profile.skills) ? last : null;
  return (
    <div className="page">
      <header className="page-head">
        <h1>Plan what to learn</h1>
        <p>
          {matches?.length
            ? "Choose the career you want to work towards."
            : "Pick a career first. Then choose skills, set your time, and get a step-by-step route."}
        </p>
        {kept && (
          <p className="notice">
            <a href={planLink(kept.code)}>Go back to your roadmap to {kept.title}</a>
          </p>
        )}
      </header>
      {matches?.length ? (
        <>
          <ul className="career-list compact">
            {matches.map(({ occupation }) => (
              <li key={occupation.occupation_id}>
                <h2>
                  <a href={planLink(occupation.occupation_id)}>{occupation.title}</a>
                </h2>
              </li>
            ))}
          </ul>
          <p>
            Something else in mind? <a href="#career">Browse all careers</a>.
          </p>
        </>
      ) : (
        <div className="row">
          <a className="button primary" href="#results">
            Go to my matches
          </a>
          <a className="button" href="#career">
            Browse careers
          </a>
        </div>
      )}
    </div>
  );
}

export function PlanPage({ code }: { code: string }) {
  const { profile } = useStore();
  const { skills } = profile;
  const key = useMemo(() => code + JSON.stringify(skills), [code, skills]);
  const { data, error, loading, retry } = useRemote(key, (signal) =>
    compareSkills(code, undefined, skills, signal),
  );
  return (
    <div className="page career">
      <CareerHead code={code} title={data?.title} view="plan" />
      {loading && <Loading>Loading skills for this career</Loading>}
      {error && (
        <Problem title="This plan can’t start yet" retry={retry}>
          <p>
            {error} You can also <a href="#career">choose another career</a>.
          </p>
        </Problem>
      )}
      {data && <Planner data={data} skills={skills} />}
      {data && <SourceNote source={data.source} />}
    </div>
  );
}

function Planner({ data, skills }: { data: Analysis; skills: StudentSkill[] }) {
  const { plan: memory } = useStore();
  const answers = JSON.stringify(skills);
  // Hours and budget outlive a change of skills. Goals and the finished route don't.
  const [{ kept, same }] = useState(() => {
    const last = memory.current?.code === data.occupation_id ? memory.current : null;
    return {
      kept: last,
      same: last?.skills === answers && last.generation === data.generation,
    };
  });
  const [result, setResult] = useState<Roadmap | null>(same ? (kept?.result ?? null) : null);
  const made = useRef(false);
  const before = (name: string) => kept?.values.find(([key]) => key === name)?.[1];
  const remember = (values: FormData, result: Roadmap | null) => {
    memory.current = {
      code: data.occupation_id,
      title: data.title,
      generation: data.generation,
      skills: answers,
      values: [...values].map(([key, value]) => [key, String(value)]),
      result,
    };
  };
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const request = useRef<AbortController | null>(null);
  const heading = useRef<HTMLHeadingElement>(null);
  const form = useRef<HTMLFormElement>(null);
  useEffect(() => () => request.current?.abort(), []);
  useEffect(() => {
    if (!result || !made.current) return;
    heading.current?.focus({ preventScroll: true });
    heading.current?.scrollIntoView({ block: "start" });
  }, [result]);

  if (data.status === "insufficient_evidence" && !data.technical.length)
    return (
      <div className="notice">
        <h2>Not enough information for a plan</h2>
        <p>
          O*NET doesn’t list rated skills or tools for this career.{" "}
          <a href="#career">Choose another career</a> to plan for.
        </p>
      </div>
    );
  return (
    <div className="stack stack-lg">
      {/* The form steps aside for the finished route but keeps its answers. */}
      <form
        ref={form}
        hidden={!!result}
        className="stack stack-lg"
        onSubmit={async (event) => {
          event.preventDefault();
          if (busy) return;
          const values = new FormData(event.currentTarget);
          const goals = values.getAll("objective").length;
          if (!goals || goals > MAX_GOALS) {
            setError(
              goals
                ? `You ticked ${goals} skills. Choose ${MAX_GOALS} or fewer for one plan.`
                : "Tick at least one skill you want to learn first.",
            );
            return;
          }
          const controller = new AbortController();
          request.current = controller;
          setBusy(true);
          setError("");
          setResult(null);
          try {
            const plan = await createPlan(data, skills, values, controller.signal);
            if (controller.signal.aborted) return;
            made.current = true;
            remember(values, plan);
            setResult(plan);
          } catch (issue) {
            if (!controller.signal.aborted)
              setError(
                issue instanceof TypeError
                  ? "We can’t reach the server right now. Try again in a moment."
                  : issue instanceof DOMException
                    ? "This is taking too long. Try again in a moment."
                    : issue instanceof Error
                      ? issue.message
                      : "The plan couldn’t be made. Try again.",
              );
          } finally {
            if (!controller.signal.aborted) setBusy(false);
          }
        }}
        onChange={(event) => {
          // The tool filter narrows what is shown. It doesn't change the plan.
          if ((event.target as unknown as HTMLInputElement).type === "search") return;
          setResult(null);
          setError("");
          remember(new FormData(event.currentTarget), null);
        }}
      >
        <GoalPicker
          data={data}
          disabled={busy}
          chosen={
            same
              ? kept?.values.flatMap(([key, value]) => (key === "objective" ? [value] : []))
              : undefined
          }
        />
        <fieldset className="stack" disabled={busy}>
          <legend>
            <h2>Fit it around your time</h2>
          </legend>
          <p className="quiet">
            All optional. With hours and weeks filled in, we can tell you whether the plan fits.
          </p>
          <div className="field-grid time-fields">
            <label className="field">
              Hours a week
              <input type="number" name="weekly" defaultValue={before("weekly")} min="0.25" max="168" step="0.25" inputMode="decimal" />
            </label>
            <label className="field">
              Number of weeks
              <input type="number" name="weeks" defaultValue={before("weeks")} min="1" max="520" inputMode="numeric" />
            </label>
            <label className="field">
              Most you can spend (₹)
              <input type="number" name="budget" defaultValue={before("budget")} min="0" max="10000000" inputMode="numeric" placeholder="0 for free only" />
            </label>
            <label className="field">
              Preferred kind of material
              <select name="format" defaultValue={before("format")}>
                <option value="">Anything</option>
                <option value="course">Courses</option>
                <option value="guide">Guides</option>
                <option value="documentation">Documentation</option>
              </select>
              <small>Used when a skill has more than one checked resource.</small>
            </label>
          </div>
        </fieldset>
        <div className="row">
          <button className="button primary" type="submit" aria-disabled={busy}>
            Create my roadmap
          </button>
          <a href={careerLink(data.occupation_id, "skills")}>Check my skills first</a>
        </div>
      </form>
      {busy && <Loading>Finding checked resources and what to do first</Loading>}
      {error && (
        <Problem title="The plan couldn’t be made">{error}</Problem>
      )}
      {result && (
        <section className="stack plan-output" aria-labelledby="plan-title">
          <header className="row spread">
            <h2 id="plan-title" ref={heading} tabIndex={-1}>
              Your roadmap to {data.title}
            </h2>
            <button
              type="button"
              className="button small"
              onClick={() => {
                setResult(null);
                if (form.current) remember(new FormData(form.current), null);
                requestAnimationFrame(() => {
                  form.current?.scrollIntoView({ block: "start" });
                  form.current?.querySelector<HTMLInputElement>("input:checked")?.focus({ preventScroll: true });
                });
              }}
            >
              Change this plan
            </button>
          </header>
          <PlanRoute plan={result} />
          {(result.steps.length > 0 || result.objectives.some((o) => o.practice)) && (
            <Save
              path="roadmap"
              label="Save roadmap"
              body={{
                inputs: result.inputs,
                plan: { ...result, inputs: undefined },
              }}
            />
          )}
        </section>
      )}
    </div>
  );
}
