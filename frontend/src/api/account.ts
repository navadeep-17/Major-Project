import { BASE } from "./base";
import type { OccupationSource } from "./careerTypes";
import type { StudentProfile } from "./types";
import type { Roadmap } from "./roadmap";

export interface Session {
  username: string;
  storage: boolean;
  csrf: string;
  expires: number;
}

type Trace = {
  input_field?: string;
  value?: number | null;
  input_text: string;
  fact_text?: string;
  node_name?: string;
  source_file: string;
  source_row: number | null;
};
export type Activity = {
  resource: string;
  state: "not_started" | "in_progress" | "completed";
  milestone: number;
};
interface Saved {
  id: number;
  career: string;
  title: string;
  strategy: string;
  version: string;
  generation: string;
  created: number;
  ratings: Record<string, number>;
}
export type SavedItem = Saved &
  (
    | { kind: "bookmark" }
    | {
        kind: "recommendation";
        payload: {
          rank: number;
          rating?: number;
          score?: number;
          profile_points?: number;
          profile_rank?: number;
          profile_percent?: number;
          interest_rank?: number;
          mean_rank?: number | null;
          candidates?: number;
          checkpoint?: string;
          seed?: number;
          source: OccupationSource;
          reasons?: Trace[];
          basis?: { context: number };
          interest_alignment: Trace[];
          existing_preparation: Trace[];
        };
      }
    | {
        kind: "roadmap";
        payload: Roadmap;
        progress: Activity[];
        completed: number;
        outdated: boolean;
      }
  );
export interface Dashboard {
  profile: StudentProfile | null;
  items: SavedItem[];
}

export class AccountError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}
/** What to tell the student when an account request fails. */
export const accountMessage = (e: unknown) =>
  e instanceof TypeError
    ? "We can’t reach your account right now. Try again in a moment."
    : e instanceof DOMException
      ? "This is taking too long. Try again in a moment."
      : e instanceof Error
        ? e.message
        : "That didn’t work. Try again.";

export async function account<T = unknown>(
  path: string,
  session: Session | null,
  body?: unknown,
): Promise<T> {
  const response = await fetch(BASE + "/account/" + path, {
    method: body === undefined ? "GET" : "POST",
    headers: {
      "X-Student-Request": "1",
      ...(session ? { "X-CSRF-Token": session.csrf } : {}),
      ...(body !== undefined ? { "Content-Type": "application/json" } : {}),
    },
    body: JSON.stringify(body),
    credentials: "include",
    cache: "no-store",
    redirect: "error",
    signal: AbortSignal.timeout(60000),
  });
  const data = await response.json().catch(() => {
    throw new AccountError(
      "Unable to read the account response. Check the dashboard before retrying.",
      response.status,
    );
  });
  if (session && response.status === 401)
    window.dispatchEvent(new Event("private-expired"));
  if (session && response.ok)
    window.dispatchEvent(new Event("private-activity"));
  if (!response.ok)
    throw new AccountError(
      typeof data?.detail === "string"
        ? data.detail
        : data?.detail?.message || "Account request failed.",
      response.status,
    );
  return data;
}
