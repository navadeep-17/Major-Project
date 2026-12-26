import { BASE, JSON_POST } from "./base";
import type {
  FieldError,
  ProfileValidationResponse,
  StudentProfile,
} from "./types";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly fields: FieldError[] = [],
  ) {
    super(message);
    this.name = "ApiError";
  }
  /** Only the server's own list of fields means the student has something to change. */
  get title() {
    return this.fields.length ? "Your profile needs a small fix" : "We couldn’t check your answers";
  }
}

/** The validator writes for developers. The common cases get a student's version. */
const plain = (message: string) =>
  message
    .replace(/^String should have at most (\d+) characters?$/, "is too long. Keep it under $1 characters.")
    .replace(/^List should have at most (\d+) items.*$/, "has too many entries. Keep up to $1.")
    .replace(/^Value error, /, "");

function readErrors(body: unknown): FieldError[] {
  if (
    !body ||
    typeof body !== "object" ||
    !("detail" in body) ||
    !Array.isArray(body.detail)
  )
    return [];
  return body.detail.flatMap((issue: unknown) => {
    if (
      !issue ||
      typeof issue !== "object" ||
      !("msg" in issue) ||
      typeof issue.msg !== "string"
    )
      return [];
    const loc =
      "loc" in issue && Array.isArray(issue.loc)
        ? issue.loc
            .slice(1)
            .map((part) => (typeof part === "number" ? `entry ${part + 1}` : part))
            .join(", ")
        : "profile";
    const field = loc.replaceAll("_", " ");
    return [{ field: field[0].toUpperCase() + field.slice(1), message: plain(issue.msg) }];
  });
}

export async function validateProfile(
  profile: StudentProfile,
): Promise<ProfileValidationResponse> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 12_000);
  try {
    const response = await fetch(`${BASE}/profiles/validate`, {
      ...JSON_POST,
      body: JSON.stringify(profile),
      signal: controller.signal,
    });
    const body: unknown = await response.json().catch(() => null);
    if (!response.ok) {
      throw new ApiError(
        response.status === 422
          ? "Fix these details, then try again."
          : "Your answers can’t be checked right now. They are still here, so try again in a moment.",
        readErrors(body),
      );
    }
    if (
      !body ||
      typeof body !== "object" ||
      !("status" in body) ||
      body.status !== "validated" ||
      !("persisted" in body) ||
      body.persisted !== false ||
      !("profile" in body)
    ) {
      throw new ApiError(
        "The server sent an unexpected reply. Try again.",
      );
    }
    return body as ProfileValidationResponse;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (controller.signal.aborted)
      throw new ApiError(
        "Checking your answers took too long. They are still here, so try again.",
      );
    throw new ApiError(
      "The server can’t be reached. Your answers are still here, so try again in a moment.",
    );
  } finally {
    window.clearTimeout(timeout);
  }
}
