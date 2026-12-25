import { Disclosure } from "../../components/Disclosure";
import type { Details } from "../../state/draft";
import { useStore } from "../../state/store";

export function Background() {
  const { draft, setDetails } = useStore();
  const d = draft.details;
  const bind = <K extends keyof Details>(name: K) => ({
    name,
    value: d[name],
    onChange: (
      e: React.ChangeEvent<HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement>,
    ) => setDetails({ [name]: e.target.value } as Pick<Details, K>),
  });
  const filled = (...keys: (keyof Details)[]) =>
    keys.some((k) => d[k] && d[k] !== "unknown") ? "Filled in" : "Optional";
  return (
    <div className="background">
      <Disclosure title="Education" note={filled("level", "field_of_study", "stage", "subjects")}>
        <div className="field-grid">
          <label className="field">
            Education level
            <input {...bind("level")} maxLength={120} autoComplete="off" placeholder="Bachelor’s, secondary school" />
          </label>
          <label className="field">
            Field of study
            <input {...bind("field_of_study")} maxLength={120} autoComplete="off" placeholder="Leave blank if undecided" />
          </label>
          <label className="field">
            Where you are now
            <select {...bind("stage")}>
              <option value="unknown">Not answered</option>
              <option value="studying">Currently studying</option>
              <option value="completed">Completed my studies</option>
              <option value="exploring">Exploring what to study</option>
            </select>
          </label>
          <label className="field full">
            Subjects you study or have studied
            <input {...bind("subjects")} placeholder="Biology, Economics, Literature" />
            <small>Separate with commas. This is about exposure, not grades.</small>
          </label>
        </div>
      </Disclosure>
      <Disclosure
        title="Interests and goals"
        note={filled("interests", "preferred_activities", "goals")}
      >
        <div className="field-grid">
          <label className="field full">
            Interests
            <textarea {...bind("interests")} rows={2} placeholder="Helping people, sustainable farming, visual storytelling" />
          </label>
          <label className="field full">
            Activities you enjoy or want to try
            <textarea {...bind("preferred_activities")} rows={2} placeholder="Making things, working with animals" />
          </label>
          <label className="field full">
            What you’d like to work towards
            <textarea {...bind("goals")} rows={2} placeholder="Explore study options, learn a practical skill" />
          </label>
        </div>
        <p className="quiet">Separate entries with commas or new lines.</p>
      </Disclosure>
      <Disclosure
        title="Qualifications, projects and certificates"
        note={filled("qualifications", "projects", "certifications")}
      >
        <p className="quiet">
          One per line, up to 15 each. These are notes for you. They are never used to rank careers
          and don’t add skills on their own.
        </p>
        <div className="field-grid">
          <label className="field full">
            Qualifications
            <textarea {...bind("qualifications")} rows={2} />
          </label>
          <label className="field full">
            Projects
            <textarea {...bind("projects")} rows={2} />
          </label>
          <label className="field full">
            Certificates
            <textarea {...bind("certifications")} rows={2} />
          </label>
        </div>
      </Disclosure>
      <Disclosure
        title="Where and how you’d like to work"
        note={filled("work_environments", "locations", "willing_to_relocate", "further_study", "target_jurisdiction")}
      >
        <div className="field-grid">
          <label className="field">
            Country or region to plan for
            <input {...bind("target_jurisdiction")} maxLength={120} placeholder="India, or anywhere else" />
            <small>Where you want to explore careers, not your citizenship.</small>
          </label>
          <label className="field">
            Cities or places you’d consider
            <input {...bind("locations")} />
          </label>
          <label className="field">
            Work settings you like
            <input {...bind("work_environments")} placeholder="Outdoors, a studio, a laboratory" />
          </label>
          <label className="field">
            Open to moving?
            <select {...bind("willing_to_relocate")}>
              <option value="">Not sure yet</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </label>
          <label className="field">
            Open to more study?
            <select {...bind("further_study")}>
              <option value="">Not sure yet</option>
              <option value="yes">Yes</option>
              <option value="no">No</option>
            </select>
          </label>
        </div>
      </Disclosure>
    </div>
  );
}
