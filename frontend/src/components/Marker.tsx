import type { SkillPossession } from "../api/types";

/** Station marks. Shape carries the meaning, so colour is never the only signal:
 *  filled = the student has it, hollow = they said not yet, dashed = they have not said. */
export function Marker({
  status,
  colour = "var(--ink)",
  rare = false,
}: {
  status: SkillPossession;
  colour?: string;
  rare?: boolean;
}) {
  return (
    <span
      className="marker"
      data-status={status}
      data-rare={rare || undefined}
      // Colour belongs to skills the student has. Other states stay neutral.
      style={status === "has_skill" ? ({ "--line": colour } as React.CSSProperties) : undefined}
      aria-hidden="true"
    />
  );
}

export const statusWords: Record<SkillPossession, string> = {
  has_skill: "You have it",
  does_not_have_skill: "You said not yet",
  unknown: "Not answered or not sure",
};

/** "Not sure" is an answer too, so it never reads as if the student had said nothing. */
export const answerWords = (row: { status: SkillPossession; basis: string }) =>
  row.status !== "unknown"
    ? statusWords[row.status]
    : row.basis === "self_reported"
      ? "You said you’re not sure"
      : row.basis === "conflicting_reports"
        ? "You gave two different answers"
        : "You haven’t told us";
