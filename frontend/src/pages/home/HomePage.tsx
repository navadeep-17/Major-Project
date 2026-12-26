import { useState } from "react";
import { findSkills, isExact, type Concept } from "../../api/concepts";
import { Combobox } from "../../components/Combobox";
import { Marker } from "../../components/Marker";
import { unrankedNote } from "../../lib/ranking";
import { nameKey, shortName } from "../../lib/text";
import { go } from "../../router";
import { useStore } from "../../state/store";
import { RouteMap } from "./RouteMap";

export function HomePage() {
  const { draft, exploration, stale, stage } = useStore();
  const [text, setText] = useState("");
  const [missing, setMissing] = useState(false);
  const started = draft.skills.length > 0;
  function start(concept: Concept) {
    stage(concept);
    go("profile");
  }
  return (
    <div className="page home">
      <section className="hero">
        <div className="hero-words">
          <h1>Start with one thing you can do</h1>
          <p>
            See careers that use your skills, find out what the work is really like, and plan what
            to learn next.
          </p>
          {started ? (
            <div className="row">
              {exploration?.data && !stale ? (
                <a className="button primary" href="#results">
                  Back to my matches
                </a>
              ) : (
                <a className="button primary" href="#profile">
                  Continue my profile
                </a>
              )}
              <a className="button" href="#career">
                Browse careers
              </a>
            </div>
          ) : (
            <>
              <div className="hero-entry">
                <Combobox
                  label="A skill or tool you’ve used"
                  placeholder="Try Python, Writing or Excel"
                  text={text}
                  onText={(next) => {
                    setText(next);
                    setMissing(false);
                  }}
                  search={async (query, signal) =>
                    (await findSkills(query, signal)).map((c) => ({
                      key: c.element_id,
                      value: c,
                      label: shortName(c.name),
                      detail: [c.description, c.used_in_ranking === false && `(${unrankedNote})`]
                        .filter(Boolean)
                        .join(" "),
                    }))
                  }
                  onPick={start}
                  pickOnEnter={(o) => isExact(o.value) || nameKey(o.label) === nameKey(text)}
                  onRaw={() => setMissing(true)}
                />
                {missing && (
                  <p role="status">
                    Nothing close to that on our list. Try another word, or{" "}
                    <a href="#profile">open your profile</a> for ideas.
                  </p>
                )}
              </div>
              <ul className="hero-links">
                <li>
                  <a href="#profile/resume">Start from a résumé</a>
                </li>
                <li>
                  <a href="#profile">Get ideas for skills to add</a>
                </li>
                <li>
                  <a href="#career">Browse all careers</a>
                </li>
              </ul>
            </>
          )}
          <p className="quiet">You don’t need an account, a résumé or work experience.</p>
        </div>
        <RouteMap />
      </section>
      <section className="reading" aria-labelledby="reading-title">
        <h2 id="reading-title">How to read the map</h2>
        <ul>
          <li>
            <Marker status="has_skill" colour="var(--line-8)" />
            <div>
              <h3>A skill you have</h3>
              <p>Only the skills you confirm are used to find careers.</p>
            </div>
          </li>
          <li>
            <Marker status="has_skill" colour="var(--line-7)" rare />
            <div>
              <h3>A skill that stands out</h3>
              <p>Few careers ask for it, so it says more about where you could go.</p>
            </div>
          </li>
          <li>
            <Marker status="does_not_have_skill" />
            <div>
              <h3>Not yet</h3>
              <p>You told us you don’t have it. It can become a step in your plan.</p>
            </div>
          </li>
          <li>
            <Marker status="unknown" />
            <div>
              <h3>You haven’t said</h3>
              <p>A blank is just a blank. We never treat it as something you lack.</p>
            </div>
          </li>
        </ul>
        <p className="quiet">
          Matches are ideas to explore. They don’t predict success and they aren’t a test of whether
          you qualify.
        </p>
      </section>
    </div>
  );
}
