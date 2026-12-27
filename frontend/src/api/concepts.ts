import { learn } from "../lib/ranking";
import { BASE, JSON_POST } from "./base";

export interface Concept {
  element_id: string;
  name: string;
  description: string | null;
  match: string;
  /** False for a tool that counts in comparisons and plans but can't change the matches. */
  used_in_ranking: boolean | null;
}
export interface ContextOption {
  key: string;
  kind: string;
  name: string;
}

const exactMatches = ["exact_name", "reviewed_alias"];
export const isExact = (concept: Concept) => exactMatches.includes(concept.match);

type Mapping = { input: string; status: string; candidates: Concept[] };

async function normalize(skills: string[], signal: AbortSignal) {
  const response = await fetch(BASE + "/skills/normalize?supported=true", {
    ...JSON_POST,
    body: JSON.stringify({ skills }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(120_000)]),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok || !Array.isArray(body?.mappings))
    throw new Error("Skill lookup is unavailable.");
  const mappings: Mapping[] = body.mappings;
  for (const { candidates } of mappings) learn(candidates);
  return mappings;
}

/** Suggestions for one typed term. Matching a concept never says the student has the skill. */
export async function findSkills(text: string, signal: AbortSignal): Promise<Concept[]> {
  return (await normalize([text], signal))[0]?.candidates ?? [];
}

/** Look up a pasted list a few terms at a time so the local encoder is not flooded. */
export async function findMany(terms: string[], signal: AbortSignal) {
  const found: Concept[][] = [];
  for (let i = 0; i < terms.length; i += 4)
    found.push(
      ...(await Promise.all(
        terms
          .slice(i, i + 4)
          .map(async (term) => (await normalize([term], signal))[0]?.candidates ?? []),
      )),
    );
  return found;
}

export async function findContext(query: string, signal: AbortSignal): Promise<ContextOption[]> {
  const response = await fetch(BASE + "/recommendations/context", {
    ...JSON_POST,
    body: JSON.stringify({ query }),
    signal: AbortSignal.any([signal, AbortSignal.timeout(120_000)]),
  });
  const rows = await response.json().catch(() => null);
  if (!response.ok || !Array.isArray(rows))
    throw new Error("Search is unavailable.");
  return rows;
}
