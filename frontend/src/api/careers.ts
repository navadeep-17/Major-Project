import { BASE, PUBLIC_REQUEST } from "./base";
import type { CareerDetailResponse, CareerListResponse } from "./careerTypes";

/** Asking again won’t help: the code or search itself is wrong. */
export class BadLink extends Error {}

async function get<T>(path: string, signal: AbortSignal): Promise<T> {
  const timeout = AbortSignal.timeout(30_000);
  try {
    const response = await fetch(`${BASE}${path}`, {
      signal: AbortSignal.any([signal, timeout]),
      ...PUBLIC_REQUEST,
    });
    const body = await response.json();
    if (!response.ok) {
      if (response.status === 404)
        throw new BadLink("We don’t have a career with that code. The link may be old.");
      if (response.status === 422)
        throw new BadLink("That search or link isn’t one we can read. Check it for typing mistakes.");
      throw new Error("Career information isn’t available right now.");
    }
    return body as T;
  } catch (error) {
    if (signal.aborted) throw error;
    if (error instanceof SyntaxError)
      throw new Error(
        "Career information came back in a form we can’t read. Try again.",
      );
    if (timeout.aborted)
      throw new Error("Loading took too long. Try again.");
    if (error instanceof TypeError)
      throw new Error(
        "Career information can’t be reached right now. Try again in a moment.",
      );
    throw error;
  }
}

export const listCareers = (q: string, family: string, page: number, signal: AbortSignal) =>
  get<CareerListResponse>(
    `/careers?${new URLSearchParams({ q, page: String(page), page_size: "20", ...(family && { family }) })}`,
    signal,
  );

export const getCareer = (id: string, signal: AbortSignal) =>
  get<CareerDetailResponse>(`/careers/${encodeURIComponent(id)}`, signal);
