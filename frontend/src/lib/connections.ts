import { isDistinctive, type Match, type Matches, type Reason } from "../api/matches";
import type { SkillEntry } from "../state/draft";
import { nameKey } from "./text";

export interface Line {
  skill: SkillEntry;
  /** Few careers list this skill, so it separates careers from one another. */
  rare: boolean;
  sharedBy: number | null;
}

export const skillReasons = (match: Match) =>
  match.reasons.filter((r) => r.input_field === "skills");
export const contextReasons = (match: Match) =>
  match.reasons.filter((r) => r.input_field !== "skills");
export const reasonFor = (match: Match, skill: SkillEntry): Reason | undefined =>
  skillReasons(match).find((r) => nameKey(r.input_text) === nameKey(skill.name));

/** Skills that link to at least one listed career, in profile order. When there are more than the
 *  diagram can hold, the ones that fewest careers share are kept. */
export function linesFor(data: Matches, skills: SkillEntry[], limit = 8) {
  const lines: Line[] = [];
  for (const skill of skills) {
    if (skill.possession !== "has_skill") continue;
    const reason = data.suggestions
      .map((m) => reasonFor(m, skill))
      .find((r) => r !== undefined);
    if (reason)
      lines.push({
        skill,
        rare: isDistinctive(reason, data.candidates),
        sharedBy: reason.shared_by,
      });
  }
  const kept = new Set(
    [...lines]
      .sort((a, b) => (a.sharedBy ?? Infinity) - (b.sharedBy ?? Infinity))
      .slice(0, limit),
  );
  return { lines: lines.filter((l) => kept.has(l)), hidden: lines.length - kept.size };
}
