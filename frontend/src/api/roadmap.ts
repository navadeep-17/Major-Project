import { BASE, JSON_POST } from "./base";
import type { OccupationSource } from "./careerTypes";
import type { Analysis, Comparison, Technical } from "./skillGaps";
import type { StudentSkill } from "./types";

interface Resource {
  id: string;
  title: string;
  provider: string;
  url: string;
  kind: string;
  hours: number | null;
  cost_inr: number | null;
  access: string;
  certification: string;
  prerequisites: string | null;
  difficulty: string | null;
  activity: string;
  milestone: string;
  verified_at: string;
}
export interface Roadmap {
  inputs?: unknown;
  source: OccupationSource;
  message: string;
  objectives: {
    skill: Comparison | Technical;
    basis: "reported_need" | "student_choice";
    resource_id: string | null;
    issue: string | null;
    /** One real task of the career to practise on. Saved plans may not have it. */
    practice?: { text: string; task: string } | null;
  }[];
  steps: {
    resource: Resource;
    end_week: number | null;
    prerequisite_for: string[];
    start_week?: number | null;
    assumes?: string[];
    needs_recheck?: boolean;
  }[];
  total_hours: number | null;
  total_cost_inr: number | null;
  timing: "within_target" | "over_target" | "unknown";
}

export async function createPlan(
  data: Analysis,
  skills: StudentSkill[],
  form: FormData,
  signal: AbortSignal,
): Promise<Roadmap> {
  const number = (key: string) =>
    form.get(key) ? Number(form.get(key)) : null;
  const inputs = {
    profile: { skills },
    generation: data.generation,
    objective_ids: form.getAll("objective"),
    preferences: {
      weekly_hours: number("weekly"),
      target_weeks: number("weeks"),
      budget_inr: number("budget"),
      preferred_types: form.getAll("format").filter(Boolean),
    },
  };
  const res = await fetch(
    BASE + "/careers/" + encodeURIComponent(data.occupation_id) + "/roadmap",
    {
      ...JSON_POST,
      signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
      body: JSON.stringify(inputs),
    },
  );
  const body = await res.json();
  if (!res.ok)
    throw new Error(
      body?.detail?.message || "Check your preferences and try again.",
    );
  if (
    body?.occupation_id !== data.occupation_id ||
    body.generation !== data.generation ||
    body.persisted !== false ||
    !Array.isArray(body.objectives) ||
    !Array.isArray(body.steps) ||
    body.steps.some(
      (step: Roadmap["steps"][number]) =>
        !step.resource?.url?.startsWith("https://") ||
        !step.resource.verified_at,
    )
  )
    throw new Error("Unexpected learning plan response.");
  return { ...body, inputs };
}
