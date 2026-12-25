import type { Activity } from "../../api/account";
import type { Roadmap } from "../../api/roadmap";
import { Disclosure } from "../../components/Disclosure";
import { Icon } from "../../components/Icon";
import { count, listNames, longDate, rupees, shortName } from "../../lib/text";

const certificates: Record<string, string> = {
  free: "Free certificate available",
  paid: "Certificate costs extra",
  not_offered: "No certificate",
};
const timing = {
  within_target: "This fits the time you set.",
  over_target: "This needs more time than you set. Try fewer goals, or add weeks.",
  unknown: "",
};

function Totals({ plan }: { plan: Roadmap }) {
  const listed = plan.steps.flatMap((s) => s.resource.hours ?? []);
  const known = listed.reduce((sum, hours) => sum + hours, 0);
  const missing = plan.steps.length - listed.length;
  return (
    <>
      <dl className="plan-totals">
        <div>
          <dt>Steps</dt>
          <dd>{plan.steps.length}</dd>
        </div>
        <div>
          <dt>Study time</dt>
          <dd>
            {plan.total_hours !== null
              ? count(plan.total_hours, "hour")
              : known
                ? `${count(known, "hour")} or more`
                : "Not published"}
          </dd>
        </div>
        <div>
          <dt>Cost of materials</dt>
          <dd>{rupees(plan.total_cost_inr)}</dd>
        </div>
      </dl>
      {timing[plan.timing] && <p>{timing[plan.timing]}</p>}
      <p className="quiet">
        {missing > 0 &&
          `${count(missing, "step")} ${missing === 1 ? "doesn’t" : "don’t"} publish a duration${plan.timing === "unknown" ? ", so we can’t say how long the whole route takes" : ""}. `}
        Allow extra time to practise. Exams, certificates and supplies aren’t included, and we only
        mention a certificate when the provider confirms it.
      </p>
    </>
  );
}

/** A plan as a route: one stop per resource, in the order to do them. */
export function PlanRoute({
  plan,
  historical = false,
  progress,
  onProgress,
}: {
  plan: Roadmap;
  historical?: boolean;
  progress?: Activity[];
  onProgress?: (activity: Activity, state: string, milestone: boolean) => void;
}) {
  const number = (id: string) => plan.steps.findIndex((s) => s.resource.id === id) + 1;
  const goalsFor = (id: string) => plan.objectives.filter((o) => o.resource_id === id);
  const unmet = plan.objectives.filter((o) => !o.resource_id);
  if (!plan.steps.length)
    return (
      <>
        <p role="status">{plan.message}</p>
        <Unmet unmet={unmet} />
      </>
    );
  let week = 1;
  return (
    <>
      <Totals plan={plan} />
      <ol className="route">
        {plan.steps.map((step, i) => {
          const { resource: r, end_week, prerequisite_for } = step;
          const from = step.start_week ?? week;
          if (end_week !== null) week = end_week + 1;
          const activity = progress?.find((a) => a.resource === r.id);
          const goals = goalsFor(r.id);
          return (
            <li key={r.id} className="route-stop" data-state={activity?.state}>
              <div className="route-mark" aria-hidden="true">
                {activity?.state === "completed" ? <Icon name="check" size={18} /> : i + 1}
              </div>
              <div className="stack stack-sm">
                <header>
                  <h3>
                    <span className="sr-only">Step {i + 1}. </span>
                    {historical ? (
                      r.title
                    ) : (
                      <a href={r.url} target="_blank" rel="noreferrer">
                        {r.title}
                        <span className="sr-only"> (opens in a new tab)</span>
                      </a>
                    )}
                  </h3>
                  <p className="quiet">
                    {r.provider}, {r.kind}
                    {r.difficulty && `, ${r.difficulty.toLowerCase()} level`}
                  </p>
                </header>
                <ul className="route-facts">
                  {end_week !== null && (
                    <li>{from >= end_week ? `Week ${end_week}` : `Weeks ${from} to ${end_week}`}</li>
                  )}
                  <li>{r.hours === null ? "Duration not published" : count(r.hours, "hour")}</li>
                  <li>{rupees(r.cost_inr)}</li>
                  {certificates[r.certification] && <li>{certificates[r.certification]}</li>}
                </ul>
                <dl className="route-steps">
                  {goals.length > 0 && (
                    <div>
                      <dt>Builds</dt>
                      <dd>{listNames(goals.map((o) => shortName(o.skill.name)))}</dd>
                    </div>
                  )}
                  {prerequisite_for.length > 0 && (
                    <div>
                      <dt>Leads to</dt>
                      <dd>
                        Step {listNames(prerequisite_for.map((id) => String(number(id))))}, so finish
                        this first.
                      </dd>
                    </div>
                  )}
                  <div>
                    <dt>Before you start</dt>
                    <dd>
                      {r.prerequisites ?? "The provider doesn’t say what to know first. Check with them."}
                      {!!step.assumes?.length &&
                        ` This plan skips ${listNames(step.assumes)} because you said you have those skills.`}
                    </dd>
                  </div>
                  <div>
                    <dt>Practise</dt>
                    <dd>{r.activity}</dd>
                  </div>
                  <div>
                    <dt>You’re done when</dt>
                    <dd>{r.milestone}</dd>
                  </div>
                  {goals.map(
                    (o) =>
                      o.practice && (
                        <div key={o.skill.element_id}>
                          <dt>Try it for real</dt>
                          <dd>
                            <PracticeTask practice={o.practice} />
                          </dd>
                        </div>
                      ),
                  )}
                </dl>
                {activity && onProgress && (
                  <div className="route-progress activity" data-state={activity.state}>
                    <label className="field">
                      Your progress
                      <select
                        aria-label={"Progress on " + r.title}
                        value={activity.state}
                        onChange={(e) => onProgress(activity, e.target.value, !!activity.milestone)}
                      >
                        <option value="not_started">Not started</option>
                        <option value="in_progress">In progress</option>
                        <option value="completed">Completed</option>
                      </select>
                    </label>
                    <label className="check">
                      <input
                        type="checkbox"
                        checked={!!activity.milestone}
                        onChange={(e) => onProgress(activity, activity.state, e.target.checked)}
                      />
                      I’ve reached “You’re done when”
                    </label>
                  </div>
                )}
                <p className="fine">
                  {r.access} Link checked {longDate(r.verified_at)}.
                  {step.needs_recheck && " That was a while ago, so check the page still fits."}
                </p>
              </div>
            </li>
          );
        })}
      </ol>
      <Unmet unmet={unmet} />
      <Disclosure title="Why these goals" note="Source records">
        <ul className="records">
          {plan.objectives.map(({ skill, basis }) => (
            <li key={skill.element_id}>
              <strong>{shortName(skill.name)}</strong>
              <span className="quiet">
                {basis === "reported_need"
                  ? "You said not yet, and O*NET rates it important. "
                  : "You chose this. "}
                {skill.evidence.source_file}, row {skill.evidence.source_row}
                {"importance" in skill.evidence
                  ? `, importance ${skill.evidence.importance} of 5, ${skill.evidence.date}`
                  : `, ${skill.evidence.category}`}
              </span>
            </li>
          ))}
        </ul>
      </Disclosure>
    </>
  );
}

/** A task O*NET lists for this career, with the server's note on how it was chosen. */
function PracticeTask({
  practice,
}: {
  practice: NonNullable<Roadmap["objectives"][number]["practice"]>;
}) {
  return (
    <>
      “{practice.task}” <span className="quiet">{practice.text}</span>
    </>
  );
}

function Unmet({ unmet }: { unmet: Roadmap["objectives"] }) {
  if (!unmet.length) return null;
  const practical = unmet.some((o) => o.practice);
  return (
    <section className="stack stack-sm unmet">
      <h3>{practical ? "Practise these without a course" : "Goals without a step"}</h3>
      <p className="quiet">
        {practical
          ? "We don’t have a checked resource for these, so start from a real task in this career."
          : "We only list resources someone has checked. A teacher or librarian may know a good one for these."}
      </p>
      <ul className="tasks">
        {unmet.map(({ skill, issue, practice }) => (
          <li key={skill.element_id}>
            <strong>{shortName(skill.name)}</strong>{" "}
            {practice ? (
              <PracticeTask practice={practice} />
            ) : (
              <span className="quiet">{issue ?? "No checked resource yet"}</span>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
