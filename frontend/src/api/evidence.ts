import { BASE, JSON_POST } from "./base";
import type { OccupationSource } from "./careerTypes";

export type EvidenceTopic = "overview" | "skills" | "interests" | "activities" | "software" | "knowledge" | "tasks" | "detailed" | "preparation";

export interface EvidenceResponse {
  status: "ready" | "insufficient_evidence";
  method: "extractive-evidence-v1";
  persisted: false;
  occupation_id: string;
  catalogue_generation: string;
  index_generation: string;
  message: string;
  source: OccupationSource;
  attribution: string;
  passages: {
    evidence_id: string;
    occupation_id: string;
    title: string;
    topic: EvidenceTopic;
    excerpt: string;
    similarity: number;
    /** The statement inside the excerpt closest to the search, when the server marks one. */
    highlight?: string | null;
    references: {
      source_file: string;
      source_field: string;
      source_row: number | null;
      element_id: string | null;
      scale_id: string | null;
      value: number | null;
      date: string | null;
    }[];
  }[];
}

export async function retrieveEvidence(
  occupationId: string,
  topic: EvidenceTopic,
  query: string,
  signal: AbortSignal,
): Promise<EvidenceResponse> {
  const timeout = AbortSignal.timeout(120_000);
  try {
    const response = await fetch(
      `${BASE}/careers/${encodeURIComponent(occupationId)}/evidence`,
      {
        ...JSON_POST,
        body: JSON.stringify({ topic, query: query.trim() || null }),
        signal: AbortSignal.any([signal, timeout]),
      },
    );
    const data = await response.json().catch(() => null);
    if (!response.ok)
      throw new Error(
        data?.detail?.message || "We can’t search the source text right now.",
      );
    if (
      data?.method !== "extractive-evidence-v1" ||
      data.persisted !== false ||
      data.occupation_id !== occupationId ||
      !["ready", "insufficient_evidence"].includes(data.status) ||
      !Array.isArray(data.passages) ||
      !data.source ||
      data.passages.some(
        (p: EvidenceResponse["passages"][number]) =>
          p.occupation_id !== occupationId ||
          p.topic !== topic ||
          !Array.isArray(p.references) ||
          typeof p.excerpt !== "string",
      )
    )
      throw new Error("We got an answer we can’t read. Try again in a moment.");
    return data as EvidenceResponse;
  } catch (error) {
    if (timeout.aborted)
      throw new Error("The search is taking too long. Try again.");
    throw error;
  }
}
