import { BASE, PUBLIC_REQUEST } from "./base";

export interface Observation {
  kind: "Knowledge" | "JobZone" | "Task" | "Education";
  name: string;
  file: string;
  row: number;
  scale: string | null;
  value: number | null;
  date: string;
}
export interface CareerContext {
  zone: {
    name: string;
    education: string;
    training: string;
    experience: string;
    row: number;
  } | null;
  related: { code: string; name: string; row: number }[];
  observations: Observation[];
  attribution: string;
}

export async function careerContext(
  code: string,
  signal: AbortSignal,
): Promise<CareerContext> {
  const response = await fetch(
    `${BASE}/careers/${encodeURIComponent(code)}/context`,
    {
      ...PUBLIC_REQUEST,
      signal: AbortSignal.any([signal, AbortSignal.timeout(30_000)]),
    },
  );
  const data = await response.json().catch(() => null);
  if (!response.ok || !Array.isArray(data?.observations))
    throw new Error("Tasks and preparation aren’t available for this career.");
  return data;
}
