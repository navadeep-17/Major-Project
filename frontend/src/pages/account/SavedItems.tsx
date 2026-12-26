import type { SavedItem } from "../../api/account";
import { Disclosure } from "../../components/Disclosure";
import { SourceNote } from "../../components/SourceNote";
import { countedReasons } from "../../lib/connections";
import { count } from "../../lib/text";
import { careerLink, planLink } from "../../router";
import { PlanRoute } from "../plan/PlanRoute";
import type { Update } from "./AccountPage";
import { Feedback } from "./Feedback";

const kinds = [
  ["roadmap", "Learning plans", "#learning-plan", "Plan what to learn"],
  ["recommendation", "Saved matches", "#results", "See your matches"],
  ["bookmark", "Bookmarked careers", "#career", "Browse careers"],
] as const;
const removeWords = {
  roadmap: "Remove plan",
  recommendation: "Remove match",
  bookmark: "Remove bookmark",
};
const ratingWords: Record<string, string> = {
  roadmap: "Your rating of this plan",
  recommendation: "Your rating of this match",
  explanation: "Your rating of the source records",
};

export function SavedItems({ items, update }: { items: SavedItem[]; update: Update }) {
  return kinds.map(([kind, title, href, action]) => {
    const entries = items.filter((i) => i.kind === kind);
    return (
      <section key={kind} className="stack" aria-labelledby={"saved-" + kind}>
        <h2 id={"saved-" + kind}>{title}</h2>
        {entries.length ? (
          <ul className="saved" data-kind={kind}>
            {entries.map((item) => (
              <Item key={item.id} item={item} update={update} />
            ))}
          </ul>
        ) : (
          <p>
            Nothing saved yet. <a href={href}>{action}</a>.
          </p>
        )}
      </section>
    );
  });
}

function Item({ item, update }: { item: SavedItem; update: Update }) {
  return (
    <li className="saved-item stack">
      <div className="row spread">
        <div>
          <h3>
            <a href={careerLink(item.career)}>{item.title}</a>
          </h3>
          <p className="quiet">
            Saved {new Date(item.created * 1000).toLocaleDateString(undefined, { dateStyle: "medium" })}
          </p>
        </div>
        <button
          type="button"
          className="link-button"
          onClick={() => {
            if (confirm("Remove this saved item and any progress or feedback on it?"))
              void update("remove", { item: item.id });
          }}
        >
          {removeWords[item.kind]}
        </button>
      </div>
      {item.kind === "recommendation" && <SavedMatch item={item} />}
      {item.kind === "roadmap" && <SavedPlan item={item} update={update} />}
      {item.kind !== "bookmark" && (
        <>
          {Object.entries(item.ratings).map(([target, rating]) => (
            <p key={target} className="rating">
              {ratingWords[target] ?? "Your rating"}: {rating} out of 5
            </p>
          ))}
          <Feedback item={item} update={update} />
        </>
      )}
    </li>
  );
}

function SavedPlan({
  item,
  update,
}: {
  item: Extract<SavedItem, { kind: "roadmap" }>;
  update: Update;
}) {
  const marked = item.progress.filter((p) => p.milestone).length;
  return (
    <>
      {item.outdated && (
        <p className="notice">
          <span>
            Some of the information behind this plan has changed since you saved it.{" "}
            <a href={planLink(item.career)}>Make an up-to-date plan</a>.
          </span>
        </p>
      )}
      {/* A plan made only of practice has no steps to count. */}
      {item.progress.length > 0 && (
        <div className="stack stack-sm">
          <p>
            <strong>
              {item.completed} of {count(item.progress.length, "step")} completed
            </strong>
            {marked > 0 && `, ${count(marked, "goal")} reached`}
          </p>
          <progress aria-label="Steps completed" value={item.completed} max={item.progress.length} />
          <p className="fine">This is your own record. It doesn’t certify a skill.</p>
        </div>
      )}
      <Disclosure title="Open the plan" open>
        <PlanRoute
          plan={item.payload}
          historical={item.outdated}
          progress={item.progress}
          onProgress={(activity, state, milestone) =>
            void update("progress", {
              item: item.id,
              resource: activity.resource,
              state,
              milestone,
            })
          }
        />
        <SourceNote source={item.payload.source} />
      </Disclosure>
    </>
  );
}

function SavedMatch({ item }: { item: Extract<SavedItem, { kind: "recommendation" }> }) {
  const p = item.payload;
  const all = p.reasons ?? [...(p.interest_alignment ?? []), ...(p.existing_preparation ?? [])];
  const reasons = p.basis ? countedReasons(all, p.basis.context) : all;
  return (
    <>
      <p>
        Number {p.rank} on your list when you saved it.
        {item.strategy !== "skills_joint" && " It came from an earlier matching method."}
      </p>
      <Disclosure title="What linked you to this career" note={count(reasons.length, "record")}>
        {reasons.length ? (
          <ul className="records">
            {reasons.map((reason, i) => (
              <li key={i}>
                <strong>{reason.fact_text ?? reason.node_name}</strong>
                <span className="quiet">
                  from your “{reason.input_text}”. {reason.source_file}
                  {reason.source_row !== null && `, row ${reason.source_row}`}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p>There were no direct records for this match.</p>
        )}
        <p className="fine">
          Method {item.version}
          {p.candidates !== undefined && `, ${count(p.candidates, "career")} compared`}
          {p.score !== undefined && `, relative score ${p.score.toFixed(3)}`}
          {p.rating !== undefined && `, experimental interest ${p.rating.toFixed(2)} of 5`}
          {p.profile_points != null && `, profile points ${p.profile_points.toFixed(3)}`}. These
          numbers only order one list. They don’t measure suitability. Catalogue generation{" "}
          <span className="evidence-id">{item.generation}</span>
        </p>
        <SourceNote source={p.source} />
      </Disclosure>
    </>
  );
}
