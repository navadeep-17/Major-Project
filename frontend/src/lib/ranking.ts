import type { StudentSkill } from "../api/types";

type Found = { element_id: string; used_in_ranking: boolean | null };

// O*NET ids of tools the ranker doesn't have, as the server names them. Nothing about the student.
const unranked = new Set<string>();

/** Remember which looked-up tools can't change the order of matches. */
export function learn<T extends Found>(found: T[]) {
  for (const c of found) if (c.used_in_ranking === false) unranked.add(c.element_id);
  return found;
}
/** A saved profile comes back without this until its tools are looked up or ranked again. */
export const unusedInRanking = (skill: Pick<StudentSkill, "canonical_element_id">) =>
  unranked.has(skill.canonical_element_id ?? "");

export const unrankedNote =
  "Counts when you compare careers, but doesn’t change your matches yet.";
