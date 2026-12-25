import type { SkillPossession, StudentProfile } from "../../api/types";
import { Marker } from "../../components/Marker";
import { shortName } from "../../lib/text";

const groups: [SkillPossession, string][] = [
  ["has_skill", "Skills you have"],
  ["does_not_have_skill", "Not yet"],
  ["unknown", "Not sure"],
];
const notes = [
  ["subjects", "Subjects"],
  ["interests", "Interests"],
  ["preferred_activities", "Activities"],
  ["goals", "Goals"],
  ["qualifications", "Qualifications"],
  ["projects", "Projects"],
  ["certifications", "Certificates"],
] as const;

export function SavedProfile({
  profile,
  edit,
}: {
  profile: StudentProfile | null;
  edit: (profile: StudentProfile) => void;
}) {
  if (!profile)
    return (
      <section className="stack stack-sm">
        <h2>Student profile</h2>
        <p>
          You haven’t saved a profile yet. <a href="#profile">Build your profile</a>, then choose
          “Save my profile”.
        </p>
      </section>
    );
  const education = [profile.education.level, profile.education.field_of_study].filter(Boolean);
  return (
    <section className="stack" aria-labelledby="saved-profile">
      <div className="row spread">
        <h2 id="saved-profile">Student profile</h2>
        <button type="button" className="button" onClick={() => edit(profile)}>
          View and edit profile
        </button>
      </div>
      {groups.map(([status, title]) => {
        const skills = profile.skills.filter((s) => s.possession === status);
        return (
          skills.length > 0 && (
            <div key={status} className="saved-skills">
              <h3>{title}</h3>
              <ul className="chips">
                {skills.map((s) => (
                  <li key={s.name} className="chip plain">
                    <Marker status={status} />
                    {shortName(s.name)}
                    {s.source === "resume_self_reported" && <small>from résumé</small>}
                  </li>
                ))}
              </ul>
            </div>
          )
        );
      })}
      <dl className="facts inline">
        {education.length > 0 && (
          <div>
            <dt>Education</dt>
            <dd>{education.join(", ")}</dd>
          </div>
        )}
        {!!profile.contexts?.length && (
          <div>
            <dt>Steering your matches</dt>
            <dd>{profile.contexts.map((c) => c.name.replace(/\.$/, "")).join("; ")}</dd>
          </div>
        )}
        {notes.map(
          ([field, label]) =>
            profile[field]?.length > 0 && (
              <div key={field}>
                <dt>{label}</dt>
                <dd>{profile[field].join("; ")}</dd>
              </div>
            ),
        )}
      </dl>
    </section>
  );
}
