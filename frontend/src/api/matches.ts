import { BASE, JSON_POST } from "./base";
import type { CareerSummary, OccupationSource } from "./careerTypes";
import type { StudentProfile } from "./types";

export interface Reason {
  input_field: string;
  input_text: string;
  node_uid: string;
  node_kind: string;
  node_name: string;
  element_id: string;
  relationship: string;
  source_file: string;
  source_row: number;
  scale_id: string | null;
  /** O*NET importance from 1 to 5. Null when the source only lists the concept. */
  value: number | null;
  date: string | null;
  /** How many ranked careers list this concept. */
  shared_by: number | null;
}
export interface Preparation {
  zone: string;
  label: string;
  education: string | null;
  education_share: number | null;
}
export interface Match {
  rank: number;
  occupation: CareerSummary;
  score: number;
  context_points: number;
  basis: { skills: number; context: number; learned: number };
  family: { code: string; title: string };
  preparation: Preparation | null;
  reasons: Reason[];
}
/** Something to confirm. Leaving it unticked says nothing about the student. */
export interface Question {
  kind: "skill" | "activity";
  key: string;
  name: string;
}
export interface Strength {
  level: "none" | "sparse" | "limited" | "good";
  recognized: number;
  distinctive: number;
  context: number;
  suggestions: string[];
  questions?: Question[];
}
export interface Matches {
  strategy: "skills_joint";
  method: string;
  generation: string;
  checkpoint: string;
  /** False when this computer trained its own copy of the published recipe. */
  published?: boolean;
  candidates: number;
  encoded: string[];
  excluded: string[];
  context_used: string[];
  profile_strength: Strength;
  suggestions: Match[];
  source: OccupationSource;
  attribution: string;
  persisted: false;
}

/** A concept in at most a tenth of careers helps tell them apart. Same rule as the server's. */
export const isDistinctive = (reason: Reason, careers: number) =>
  reason.shared_by !== null && reason.shared_by <= careers * 0.1;

export async function rankCareers(
  profile: StudentProfile,
  signal: AbortSignal,
): Promise<Matches> {
  const response = await fetch(BASE + "/recommendations/skills", {
    ...JSON_POST,
    body: JSON.stringify(profile),
    signal: AbortSignal.any([signal, AbortSignal.timeout(90_000)]),
  });
  const data = await response.json().catch(() => null);
  if (response.status === 503)
    throw new Error("Career matching isn’t available on this server right now.");
  if (
    !response.ok ||
    data?.persisted !== false ||
    !Array.isArray(data.suggestions) ||
    !data.source
  )
    throw new Error("Your matches couldn’t be loaded.");
  return data;
}

/** Field names depend on the ranker in use, so the inspection view reads whatever arrives. */
export type Trace = { occupation_id: string } & Record<string, unknown>;

export async function inspectMatches(
  profile: StudentProfile,
  signal: AbortSignal,
): Promise<Trace[]> {
  const response = await fetch(BASE + "/recommendations/skills/inspect", {
    ...JSON_POST,
    body: JSON.stringify(profile),
    signal: AbortSignal.any([signal, AbortSignal.timeout(60_000)]),
  });
  const rows = await response.json().catch(() => null);
  if (!response.ok || !Array.isArray(rows))
    throw new Error("The calculation can’t be shown right now.");
  return rows;
}
