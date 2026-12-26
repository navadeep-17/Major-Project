import { BASE, JSON_POST } from "./base";
import type { EvidenceResponse } from "./evidence";
import type { StudentProfile } from "./types";

export interface ExplanationInput {
  occupationId: string;
  generation: string;
  strategy: "skills_joint";
  profile: StudentProfile;
}

export type Section = "overview" | "skills" | "interests" | "tasks" | "preparation" | "next_checks";

export interface Claim {
  kind: "reason" | "reported_absence" | "reported_skill" | "unknown";
  text: string;
  citation: EvidenceResponse["passages"][number];
  section?: Section;
  quote?: string;
  reference?: EvidenceResponse["passages"][number]["references"][number];
  /** What the student said about this item, such as “study area” or “not mentioned”. */
  student?: string | null;
  /** Google receives this quote if the student asks Gemini to write. */
  can_send?: boolean;
}

export type Topic = "skills" | "interests" | "work" | "preparation" | "resources";

/** One sentence by Gemini that passed the server’s check, with the text it was checked against. */
export interface Sentence {
  topic: Topic;
  text: string;
  sources: {
    text: string;
    note: string;
    student: string;
    reference: NonNullable<Claim["reference"]> | null;
    url: string | null;
  }[];
}

export interface Explanation {
  source: EvidenceResponse["source"];
  mode?: "gemini" | "local";
  summary?: { text: string; supported_by: number[] }[];
  claims: Claim[];
  narrative?: Sentence[];
  /** The topic left out because one of its sentences failed the check. */
  withheld?: Topic | null;
}

/** An explanation never affects matches, so the page can say it is off instead of raising an alarm. */
export class ExplanationUnavailable extends Error {}

/** Composed on this server from its own O*NET copy. Nothing goes to an outside provider. */
export const explainLocally = (input: ExplanationInput, signal: AbortSignal) =>
  request("/recommendations/explain/local", input, {}, signal);

/** Sends public facts and the names of matching entries to Google, so it needs consent every time. */
export async function explainWithGemini(
  input: ExplanationInput,
  consent: boolean,
  signal: AbortSignal,
) {
  if (!consent) throw new Error("Consent required.");
  const result = await request("/recommendations/explain", input, { adult_consent: consent }, signal);
  if (!result.narrative?.length || result.narrative.some((s) => !s.text || !s.sources?.length))
    throw new Error(unreadable);
  return result;
}

const unreadable = "The explanation came back in a form we can’t check, so it isn’t shown.";

async function request(
  path: string,
  { occupationId, profile, strategy, generation }: ExplanationInput,
  extra: object,
  signal: AbortSignal,
): Promise<Explanation> {
  const response = await fetch(BASE + path, {
    ...JSON_POST,
    body: JSON.stringify({
      profile,
      strategy,
      generation,
      occupation_id: occupationId,
      ...extra,
    }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(120_000)]),
  });
  const data = await response.json().catch(() => null);
  if (response.status === 503 || response.status === 404) throw new ExplanationUnavailable();
  if (!response.ok)
    throw new Error(data?.detail?.message || "The explanation isn’t available.");
  if (
    data?.occupation_id !== occupationId ||
    data.generation !== generation ||
    data.persisted !== false ||
    !data.source ||
    !Array.isArray(data.claims) ||
    data.claims[0]?.kind !== "reason" ||
    data.claims.some(
      (claim: Claim) =>
        typeof claim.text !== "string" ||
        claim.citation?.occupation_id !== occupationId ||
        !claim.citation.evidence_id ||
        typeof claim.citation.excerpt !== "string" ||
        !Array.isArray(claim.citation.references),
    )
  )
    throw new Error(unreadable);
  return data;
}
