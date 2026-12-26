import type { Additions } from "../api/resumes";
import { sections } from "../api/resumes";
import type { ContextChoice, StudentProfile, StudentSkill } from "../api/types";
import { nameKey } from "../lib/text";

/** `line` is the colour slot (1 to 8) a skill keeps while the student has it. Never sent. */
export type SkillEntry = StudentSkill & { id: number; line?: number };

/** Typed notes stay as text until they are sent, so commas and line breaks survive editing. */
export interface Details {
  level: string;
  field_of_study: string;
  stage: StudentProfile["education"]["stage"];
  subjects: string;
  interests: string;
  preferred_activities: string;
  goals: string;
  qualifications: string;
  projects: string;
  certifications: string;
  work_environments: string;
  locations: string;
  willing_to_relocate: "" | "yes" | "no";
  further_study: "" | "yes" | "no";
  target_jurisdiction: string;
}

export interface Draft {
  skills: SkillEntry[];
  contexts: ContextChoice[];
  details: Details;
}

export const MAX_SKILLS = 50;
export const MAX_CONTEXTS = 16;

export const emptyDraft: Draft = {
  skills: [],
  contexts: [],
  details: {
    level: "",
    field_of_study: "",
    stage: "unknown",
    subjects: "",
    interests: "",
    preferred_activities: "",
    goals: "",
    qualifications: "",
    projects: "",
    certifications: "",
    work_environments: "",
    locations: "",
    willing_to_relocate: "",
    further_study: "",
    target_jurisdiction: "",
  },
};

const list = (text: string) =>
  text
    .split(/[,\n]/)
    .map((item) => item.trim())
    .filter(Boolean);
const lines = (text: string) =>
  text
    .split("\n")
    .map((item) => item.trim())
    .filter(Boolean);
const text = (value: string) => value.trim() || null;
const choice = (value: "" | "yes" | "no") => (value ? value === "yes" : null);
const answer = (value: boolean | null) =>
  value === null ? "" : value ? "yes" : "no";

export function toProfile({ skills, contexts, details: d }: Draft): StudentProfile {
  return {
    education: {
      level: text(d.level),
      field_of_study: text(d.field_of_study),
      stage: d.stage,
    },
    qualifications: lines(d.qualifications),
    projects: lines(d.projects),
    certifications: lines(d.certifications),
    contexts: contexts.map(({ role, key, name, confirmed }) => ({ role, key, name, confirmed })),
    subjects: list(d.subjects),
    interests: list(d.interests),
    preferred_activities: list(d.preferred_activities),
    goals: list(d.goals),
    // One fixed order of fields, so the same answers always compare as equal.
    skills: skills.map(({ name, canonical_element_id, possession, proficiency, source }) => ({
      name,
      canonical_element_id,
      possession,
      proficiency,
      source,
    })),
    preferences: {
      work_environments: list(d.work_environments),
      locations: list(d.locations),
      willing_to_relocate: choice(d.willing_to_relocate),
      further_study: choice(d.further_study),
      target_jurisdiction: text(d.target_jurisdiction),
    },
  };
}

export function fromProfile(profile: StudentProfile): Draft {
  return {
    skills: profile.skills.map((skill, id) => ({ ...skill, id })),
    contexts: profile.contexts ?? [],
    details: {
      level: profile.education.level ?? "",
      field_of_study: profile.education.field_of_study ?? "",
      stage: profile.education.stage,
      subjects: profile.subjects.join(", "),
      interests: profile.interests.join(", "),
      preferred_activities: profile.preferred_activities.join(", "),
      goals: profile.goals.join(", "),
      qualifications: (profile.qualifications ?? []).join("\n"),
      projects: (profile.projects ?? []).join("\n"),
      certifications: (profile.certifications ?? []).join("\n"),
      work_environments: profile.preferences.work_environments.join(", "),
      locations: profile.preferences.locations.join(", "),
      willing_to_relocate: answer(profile.preferences.willing_to_relocate),
      further_study: answer(profile.preferences.further_study),
      target_jurisdiction: profile.preferences.target_jurisdiction ?? "",
    },
  };
}

export const sameAnswers = (a: StudentProfile, b: StudentProfile) =>
  JSON.stringify(a) === JSON.stringify(b);

/** Free-text notes are for validation and optional owner storage only, never for ranking. */
export const forRanking = (profile: StudentProfile): StudentProfile => ({
  ...profile,
  qualifications: [],
  projects: [],
  certifications: [],
});

/** Only the answers that can change the order of matches. A "not yet" blocks a skill the student
 *  has when both name the same tool. The server knows every other name for a tool and this page
 *  doesn't, so a "not yet" counts here whenever either side has no O*NET id to compare. */
export function rankingKey(profile: StudentProfile) {
  const have = profile.skills.filter((s) => s.possession === "has_skill");
  const unsure = have.some((s) => !s.canonical_element_id);
  const ids = new Set(have.map((s) => s.canonical_element_id));
  const names = new Set(have.map((s) => nameKey(s.name)));
  const blocks = profile.skills.filter(
    (s) =>
      s.possession !== "has_skill" &&
      (!s.canonical_element_id ||
        unsure ||
        ids.has(s.canonical_element_id) ||
        names.has(nameKey(s.name))),
  );
  const skill = (s: StudentSkill) => JSON.stringify([nameKey(s.name), s.canonical_element_id]);
  return JSON.stringify([
    have.map(skill).sort(),
    blocks.map(skill).sort(),
    (profile.contexts ?? []).map((c) => c.role + " " + c.key).sort(),
    profile.interests.map(nameKey).sort(),
    profile.preferred_activities.map(nameKey).sort(),
  ]);
}

export const findSkill = (
  skills: SkillEntry[],
  { name, canonical_element_id: id }: Pick<StudentSkill, "name" | "canonical_element_id">,
) =>
  skills.find(
    (s) => nameKey(s.name) === nameKey(name) || (!!id && s.canonical_element_id === id),
  );

/** Give each skill the student has the lowest free line, so adding or removing one never
 *  repaints the others. Past eight, a skill has no colour of its own. */
export function withLines(draft: Draft): Draft {
  const used = new Set(
    draft.skills.flatMap((s) => (s.possession === "has_skill" && s.line) || []),
  );
  const skills = draft.skills.map((skill) => {
    // An unmatched note can't lead to a career, so it doesn't use up a colour.
    if (skill.possession !== "has_skill" || !skill.canonical_element_id)
      return skill.line ? { ...skill, line: undefined } : skill;
    if (skill.line) return skill;
    const line = [1, 2, 3, 4, 5, 6, 7, 8].find((n) => !used.has(n));
    if (!line) return skill;
    used.add(line);
    return { ...skill, line };
  });
  return { ...draft, skills };
}

export const nextId = (skills: SkillEntry[]) =>
  skills.reduce((top, s) => Math.max(top, s.id), -1) + 1;

/** Add reviewed entries. Existing answers always win, and a conflict changes nothing. */
export function mergeAdditions(draft: Draft, changes: Additions): Draft {
  const details = { ...draft.details };
  for (const section of sections) {
    const existing = lines(details[section]);
    const seen = new Set(existing.map(nameKey));
    for (const value of changes[section]) {
      if (!seen.has(nameKey(value))) existing.push(value);
      seen.add(nameKey(value));
    }
    if (existing.length > 15)
      throw new Error("Keep at most 15 entries in each of the notes sections.");
    details[section] = existing.join("\n");
  }
  const skills = [...draft.skills];
  for (const skill of changes.skills) {
    if (findSkill(skills, skill))
      throw new Error(
        `${skill.name} is already on your list or selected twice. Untick it to continue. Your earlier answers were kept.`,
      );
    skills.push({ ...skill, id: nextId(skills) });
  }
  if (skills.length > MAX_SKILLS)
    throw new Error(`Keep at most ${MAX_SKILLS} skills.`);
  return { ...draft, details, skills };
}
