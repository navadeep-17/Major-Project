import { learn } from "../lib/ranking";
import { BASE, PUBLIC_REQUEST } from "./base";
import type { StudentSkill } from "./types";

export const sections = [
  "qualifications",
  "projects",
  "certifications",
] as const;
type Section = (typeof sections)[number];
export type Additions = Record<Section, string[]> & { skills: StudentSkill[] };
export type Candidate = {
  element_id: string;
  name: string;
  description: string | null;
  used_in_ranking: boolean | null;
};
export interface Row {
  field: Section | "skills";
  line: number;
  text: string;
  include: boolean;
  choices?: Candidate[];
  alternatives?: Candidate[];
  match?: "exact" | "ambiguous" | "candidates";
  selected?: string;
}

type Review = Record<Section, { line: number; text: string }[]> & {
  persisted: false;
  vocabulary: Candidate[];
  skills: {
    line: number;
    mapping: {
      input: string;
      status: Row["match"];
      canonical_element_id: string | null;
      candidates: Candidate[];
    };
  }[];
};

export async function reviewResume(
  file: File,
  signal: AbortSignal,
): Promise<Row[]> {
  const api = new URL(BASE, window.location.origin);
  if (!["localhost", "127.0.0.1", "[::1]"].includes(api.hostname)) {
    throw new Error(
      "Résumé review requires a local backend. Enter your details manually.",
    );
  }
  const type = /\.pdf$/i.test(file.name)
    ? "application/pdf"
    : /\.docx$/i.test(file.name)
      ? "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
      : "";
  if (!type || !file.size)
    throw new Error("Choose a nonempty PDF or DOCX file.");
  if (file.size > 2 * 1024 * 1024)
    throw new Error("Choose a file up to 2 MiB.");
  const response = await fetch(BASE + "/resumes/review", {
    method: "POST",
    body: file,
    signal: AbortSignal.any([signal, AbortSignal.timeout(30000)]),
    headers: { "Content-Type": type, "X-Resume-Consent": "review" },
    ...PUBLIC_REQUEST,
    referrerPolicy: "no-referrer",
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || data?.persisted !== false)
    throw new Error(
      typeof data?.detail === "string"
        ? data.detail
        : "Local review unavailable. You can enter details manually.",
    );
  const review: Review = data;
  learn([...review.vocabulary, ...review.skills.flatMap((s) => s.mapping.candidates)]);
  return [
    ...review.skills.map(({ line, mapping }): Row => ({
      field: "skills",
      line,
      text: mapping.input,
      include: false,
      choices: mapping.candidates,
      match: mapping.status,
      alternatives: review.vocabulary.filter(
        (c) =>
          !mapping.candidates.some(
            (match) => match.element_id === c.element_id,
          ),
      ),
      selected: mapping.canonical_element_id ?? "",
    })),
    ...sections.flatMap((field) =>
      review[field].map((entry) => ({ ...entry, field, include: false })),
    ),
  ];
}

export function chosenSkill(row: Row) {
  return (
    row.choices?.find((c) => c.element_id === row.selected) ??
    row.alternatives?.find((c) => c.element_id === row.selected)
  );
}

export function additions(rows: Row[]): Additions {
  const changes: Additions = {
    skills: [],
    qualifications: [],
    projects: [],
    certifications: [],
  };
  for (const row of rows.filter((item) => item.include)) {
    if (row.field === "skills") {
      const choice = chosenSkill(row);
      if (!choice)
        throw new Error("Choose the intended skill before including it.");
      changes.skills.push({
        name: choice.name,
        canonical_element_id: choice.element_id,
        possession: "has_skill",
        proficiency: "unknown",
        source: "resume_self_reported",
      });
    } else {
      if (!row.text.trim())
        throw new Error("Enter a value or uncheck the empty entry.");
      changes[row.field].push(row.text.trim());
    }
  }
  return changes;
}
