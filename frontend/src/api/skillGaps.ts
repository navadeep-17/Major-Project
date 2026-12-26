import { BASE, JSON_POST } from "./base";
import type { OccupationSource } from "./careerTypes";
import type { SkillPossession, StudentSkill } from "./types";

/** Why an item is worth looking at first, from public counts. Older servers don't send it. */
export interface Priority {
  rank: number;
  level: "high" | "medium" | "low";
  basis: string[];
  in_demand?: boolean | null;
  hot_technology?: boolean | null;
}

export interface Comparison {
  element_id: string;
  name: string;
  description: string | null;
  status: SkillPossession;
  basis: "self_reported" | "unreported" | "conflicting_reports";
  evidence: {
    importance: number;
    source_file: string;
    source_row: number;
    date: string;
    scale_id: "IM";
  };
  priority?: Priority | null;
}

export type Technical = Pick<
  Comparison,
  "element_id" | "name" | "basis" | "status" | "priority"
> & {
  sources: StudentSkill["source"][];
  evidence: {
    relationship: "USES_SOFTWARE";
    source_file: string;
    source_row: number;
    category: string;
    category_id: string;
    edge_id: string;
  };
};
export interface Analysis {
  title: string;
  generation: string;
  occupation_id: string;
  status: "ready" | "insufficient_evidence";
  source: OccupationSource;
  comparisons: Comparison[];
  technical: Technical[];
  learning_need_ids: string[];
  suggested_goal_ids?: string[];
  outside_evidence: string[];
  unresolved: {
    input: string;
    status: "ambiguous" | "candidates" | "unmapped";
    candidates: { name: string; element_id: string }[];
  }[];
}

export async function compareSkills(
  occupationId: string,
  generation: string | undefined,
  skills: StudentSkill[],
  signal: AbortSignal,
): Promise<Analysis> {
  const response = await fetch(
    BASE + "/careers/" + encodeURIComponent(occupationId) + "/skill-gaps",
    {
      ...JSON_POST,
      body: JSON.stringify({ generation, profile: { skills } }),
      signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    },
  );
  const data = await response.json().catch(() => null);
  if (!response.ok)
    throw new Error(
      data?.detail?.message ||
        (response.status === 422
          ? "Something in your profile can’t be compared. Check your skills and try again."
          : "We can’t compare your skills right now. Try again in a moment."),
    );
  if (
    data?.method !== "occupational-skill-comparison-v1" ||
    data.persisted !== false ||
    data.occupation_id !== occupationId ||
    !data.generation ||
    (generation !== undefined &&
      ![data.generation, data.graph_generation].includes(generation)) ||
    !data.source ||
    !Array.isArray(data.technical) ||
    data.technical.some(
      (r: Technical) =>
        r.evidence?.relationship !== "USES_SOFTWARE" ||
        !r.element_id.startsWith("sw:"),
    ) ||
    !Array.isArray(data.comparisons) ||
    !Array.isArray(data.learning_need_ids) ||
    !Array.isArray(data.unresolved) ||
    !Array.isArray(data.outside_evidence) ||
    data.status !==
      (data.comparisons.length ? "ready" : "insufficient_evidence") ||
    data.comparisons.some(
      (row: Comparison) =>
        !["has_skill", "does_not_have_skill", "unknown"].includes(row.status) ||
        row.evidence?.scale_id !== "IM" ||
        !Number.isFinite(row.evidence.importance),
    ) ||
    data.unresolved.some(
      (row: Analysis["unresolved"][number]) => !Array.isArray(row.candidates),
    )
  )
    throw new Error("We got an answer we can’t read. Try again in a moment.");
  return data;
}
