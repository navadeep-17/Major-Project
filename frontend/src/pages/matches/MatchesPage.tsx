import { useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import { ApiError } from "../../api/client";
import type { Match, Matches } from "../../api/matches";
import type { StudentProfile } from "../../api/types";
import { Icon } from "../../components/Icon";
import { Loading, Problem } from "../../components/Notice";
import { SourceNote } from "../../components/SourceNote";
import { linesFor } from "../../lib/connections";
import { focusNext } from "../../lib/focus";
import { count, sentence } from "../../lib/text";
import { careerLink } from "../../router";
import { forRanking } from "../../state/draft";
import { useStore } from "../../state/store";
import { MatchDetail } from "./MatchDetail";
import { MatchList } from "./MatchList";
import { LeftOut, StrengthNotice } from "./Strength";

export function MatchesPage({ selected }: { selected?: string }) {
  const { exploration, stale, retry } = useStore();
  if (!exploration || stale) return <Start changed={!!exploration} />;
  return (
    <div className="page">
      <header className="page-head">
        <h1>Careers that use your skills</h1>
        {exploration.data && exploration.data.suggestions.length > 0 && (
          <p>
            {exploration.data.suggestions.length} to explore, from{" "}
            {count(exploration.data.candidates, "career")}. The strongest links to your profile come
            first.
          </p>
        )}
      </header>
      {exploration.error ? (
        <Problem title="Your matches didn’t load" retry={retry}>
          <p>
            {exploration.error} Your profile is still here. You can also{" "}
            <a href="#career">browse careers</a> in the meantime.
          </p>
        </Problem>
      ) : !exploration.data ? (
        <>
          <Loading>Following your skills to careers that use them</Loading>
          <div className="skeleton" aria-hidden="true">
            {[1, 2, 3, 4].map((n) => (
              <span key={n} />
            ))}
          </div>
        </>
      ) : (
        <Results
          key={exploration.key}
          selected={selected}
          data={exploration.data}
          ranked={exploration.profile}
        />
      )}
    </div>
  );
}

function Start({ changed }: { changed: boolean }) {
  const { draft, explore } = useStore();
  const [error, setError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const ready = draft.skills.some((s) => s.possession === "has_skill");
  return (
    <div className="page">
      <header className="page-head">
        <h1>
          {changed ? "Your profile has changed" : ready ? "Ready when you are" : "No matches yet"}
        </h1>
        <p>
          {changed && ready
            ? "Your last matches used your earlier answers. Update them to see what’s different."
            : ready
              ? "You’ve added skills but haven’t looked for matches yet."
              : "Add at least one skill you have, and we’ll show careers that use it."}
        </p>
      </header>
      <div className="row">
        {ready && (
          <button
            type="button"
            className="button primary"
            disabled={busy}
            onClick={async () => {
              setBusy(true);
              setError(null);
              try {
                await explore();
              } catch (issue) {
                setError(
                  issue instanceof ApiError
                    ? issue
                    : new ApiError("Something went wrong. Try again."),
                );
                setBusy(false);
              }
            }}
          >
            {busy ? "Checking your answers…" : changed ? "Update my matches" : "See my matches"}
          </button>
        )}
        <a className={ready ? "button" : "button primary"} href="#profile">
          {ready ? "Edit my profile" : "Add my skills"}
        </a>
        <a className="button" href="#career">
          Browse careers
        </a>
      </div>
      {error && (
        <Problem title={error.title}>
          {[error.message, ...error.fields.map((f) => `${sentence(f.field)}: ${f.message}`)].join(
            " ",
          )}
        </Problem>
      )}
    </div>
  );
}

function Results({
  selected: requested,
  data,
  ranked,
}: {
  selected?: string;
  data: Matches;
  ranked: StudentProfile;
}) {
  const { draft, profile: answers, picked, togglePick, filters, setFilters } = useStore();
  const { family, zone } = filters;
  // Same order either way, but the newest answers make for a truer explanation.
  const profile = useMemo(() => forRanking(answers), [answers]);
  const selected = data.suggestions.find((m) => m.occupation.occupation_id === requested)
    ?.occupation.occupation_id;
  const { skills } = draft;
  const { lines, hidden } = useMemo(() => linesFor(data, skills), [data, skills]);
  const heading = useRef<HTMLHeadingElement>(null);
  const pane = useRef<HTMLDivElement>(null);
  const before = useRef(selected);

  // On a narrow screen the list and the career are separate views, so focus follows. On a wide
  // screen they sit side by side and focus stays in the list.
  useEffect(() => {
    if (before.current === selected) return;
    const previous = before.current;
    before.current = selected;
    if (!window.matchMedia("(max-width: 60rem)").matches) return;
    if (selected) {
      window.scrollTo(0, 0);
      heading.current?.focus({ preventScroll: true });
    } else if (previous) {
      document.querySelector<HTMLElement>(`[data-code="${CSS.escape(previous)}"] a`)?.focus();
    }
  }, [selected]);

  const unique = (pick: (m: Match) => [string, string] | null) => [
    ...new Map(data.suggestions.map(pick).filter((x) => x !== null)).entries(),
  ];
  const families = unique((m) => [m.family.code, m.family.title]);
  const zones = unique(
    (m) =>
      m.preparation && [m.preparation.zone, sentence(m.preparation.label.replace(/ needed$/i, ""))],
  ).sort();
  const matching = (inFamily: string, inZone: string) =>
    data.suggestions.filter(
      (m) =>
        (!inFamily || m.family.code === inFamily) && (!inZone || m.preparation?.zone === inZone),
    );
  const visible = matching(family, zone);
  const holds = (list: Match[]) => list.some((m) => m.occupation.occupation_id === selected);
  // The open career always comes from the filtered list. An empty list opens none.
  const current = visible.find((m) => m.occupation.occupation_id === selected) ?? visible[0];
  const open = current?.occupation.occupation_id;

  const filter = (inFamily: string, inZone: string) => {
    setFilters({ family: inFamily, zone: inZone });
    // The address must not keep naming a career the student has just filtered out.
    if (selected && !holds(matching(inFamily, inZone))) window.location.replace("#results");
  };
  // Going to a match by link or by Back outranks a filter that hides it.
  useLayoutEffect(() => {
    if (selected && !holds(visible)) filter("", "");
  }, [selected]);
  useEffect(() => {
    pane.current?.scrollTo(0, 0);
  }, [open]);

  if (!data.suggestions.length)
    return (
      <div className="stack">
        <StrengthNotice data={data} ranked={ranked} />
        <LeftOut data={data} ranked={ranked} profile={profile} />
      </div>
    );
  return (
    <>
      <StrengthNotice data={data} ranked={ranked} />
      <div className="matches" data-selected={selected ? "" : undefined}>
        <div className="matches-list stack">
          {requested && !selected && (
            <p className="notice" role="status">
              <span>
                That career isn’t in your matches.{" "}
                <a href={careerLink(requested)}>See its own page</a>.
              </span>
            </p>
          )}
          {(families.length > 1 || zones.length > 1) && (
            <div className="filters">
              {families.length > 1 && (
                <label className="field">
                  Career family
                  <select value={family} onChange={(e) => filter(e.target.value, zone)}>
                    <option value="">All families</option>
                    {families.map(([id, title]) => (
                      <option key={id} value={id}>
                        {title}
                      </option>
                    ))}
                  </select>
                </label>
              )}
              {zones.length > 1 && (
                <label className="field">
                  Preparation
                  <select value={zone} onChange={(e) => filter(family, e.target.value)}>
                    <option value="">Any amount</option>
                    {zones.map(([id, label]) => (
                      <option key={id} value={id}>
                        {label}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          )}
          <p role="status" className="sr-only">
            Showing {visible.length} of {data.suggestions.length} careers
          </p>
          {visible.length ? (
            <MatchList
              matches={visible}
              lines={lines}
              hidden={hidden}
              selected={open}
            />
          ) : (
            <div className="notice">
              <p>None of your matches fit both filters.</p>
              <div className="row">
                <button
                  type="button"
                  className="button small"
                  onClick={() => {
                    filter("", "");
                    focusNext(() => document.querySelector<HTMLElement>(".filters select"));
                  }}
                >
                  Clear filters
                </button>
              </div>
            </div>
          )}
          <LeftOut data={data} ranked={ranked} profile={profile} />
          <p className="quiet">
            <a href="#profile">Edit my profile</a>
          </p>
          <SourceNote source={data.source} />
        </div>
        {current && (
          <div className="match-detail" ref={pane}>
            <a className="back" href="#results">
              <Icon name="back" size={18} /> All matches
            </a>
            <MatchDetail
              key={open}
              match={current}
              data={data}
              profile={profile}
              heading={heading}
            />
          </div>
        )}
        {picked.length > 0 && (
          <div className="compare-bar" role="region" aria-label="Careers to compare">
            <p>
              {picked.length === 1
                ? "Pick one or two more to compare"
                : `${picked.length} careers picked`}
            </p>
            <div className="row">
              {picked.length > 1 && (
                <a className="button primary" href={`#compare/${picked.join(",")}`}>
                  Compare them
                </a>
              )}
              <button
                type="button"
                className="link-button"
                onClick={() => {
                  picked.forEach(togglePick);
                  focusNext(() => {
                    const box = document.querySelector<HTMLElement>(".compare-check input");
                    return box?.offsetParent ? box : heading.current;
                  });
                }}
              >
                Clear
              </button>
            </div>
          </div>
        )}
      </div>
    </>
  );
}
