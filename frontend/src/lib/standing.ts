import type { CareerDetail } from "../api/careerTypes";
import type { Analysis, Comparison, Technical } from "../api/skillGaps";

/** O*NET treats 3 of 5 as "important". The server uses the same line for learning needs. */
export const IMPORTANT = 3;

/** Sort one comparison into what a student can act on. Unknown stays separate from absent. */
export function standing(data: Analysis) {
  const needs = new Set(data.learning_need_ids);
  const ordered = [...data.comparisons].sort(
    (a, b) =>
      (a.priority?.rank ?? Infinity) - (b.priority?.rank ?? Infinity) ||
      b.evidence.importance - a.evidence.importance,
  );
  const pick = (test: (row: Comparison) => boolean) => ordered.filter(test);
  const important = (row: Comparison) => row.evidence.importance >= IMPORTANT;
  return {
    important: pick(important),
    have: pick((r) => r.status === "has_skill"),
    next: pick((r) => needs.has(r.element_id)),
    laterNo: pick((r) => r.status === "does_not_have_skill" && !needs.has(r.element_id)),
    ask: pick((r) => r.status === "unknown" && important(r)),
    askMinor: pick((r) => r.status === "unknown" && !important(r)),
  };
}

/** O*NET flags for tools that show up often in US job ads. */
export function demandNote(row: Technical, career?: CareerDetail) {
  const flags = row.priority ??
    career?.software_skills?.find((s) => s.workplace_example === row.name);
  return flags?.in_demand
    ? "Often asked for in US job ads for this work"
    : flags?.hot_technology
      ? "Often asked for across US job ads"
      : "";
}

/** Tools the student has answered about first, then the ones worth knowing about. */
export function orderTools(data: Analysis, career?: CareerDetail) {
  const weight = (row: Technical) =>
    demandNote(row, career).includes("this work") ? 0 : demandNote(row, career) ? 1 : 2;
  return [...data.technical].sort(
    (a, b) =>
      Number(b.status !== "unknown") - Number(a.status !== "unknown") ||
      (a.priority?.rank ?? Infinity) - (b.priority?.rank ?? Infinity) ||
      weight(a) - weight(b) ||
      a.name.localeCompare(b.name),
  );
}
