import { useEffect, useRef, useState } from "react";
import {
  explainWithGemini,
  ExplanationUnavailable,
  type Explanation,
  type ExplanationInput,
} from "../api/explanations";
import { Loading } from "./Notice";

/** Asking Google is optional, needs consent for each request, and changes no match. */
export function GeminiRequest({
  input,
  onResult,
}: {
  input: ExplanationInput;
  onResult: (result: Explanation) => void;
}) {
  const [consent, setConsent] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [unavailable, setUnavailable] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function generate() {
    if (!consent || loading) return;
    const controller = new AbortController();
    active.current = controller;
    setConsent(false);
    setLoading(true);
    setError("");
    setUnavailable(false);
    try {
      const response = await explainWithGemini(input, consent, controller.signal);
      if (!controller.signal.aborted) onResult(response);
    } catch (issue) {
      if (controller.signal.aborted) return;
      if (issue instanceof ExplanationUnavailable) setUnavailable(true);
      else
        setError(
          issue instanceof TypeError
            ? "The explanation service can’t be reached."
            : issue instanceof Error && issue.name === "TimeoutError"
              ? "The explanation took too long. Try again later."
              : issue instanceof Error
                ? issue.message
                : "The explanation isn’t available.",
        );
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  return (
    <details className="gemini">
      <summary>Have Google Gemini pick out the key facts</summary>
      <div className="stack">
        <p className="quiet">
          If you agree, Google receives this career, public O*NET facts and which categories matched
          your profile. These can reveal your interests or skills. What you typed stays on this
          server, and Gemini never sees scores or ranks. Google may keep or review requests under
          its{" "}
          <a href="https://ai.google.dev/gemini-api/terms" target="_blank" rel="noreferrer">
            service terms
          </a>
          . Skipping this changes nothing.
        </p>
        <label className="check">
          <input
            type="checkbox"
            disabled={loading}
            checked={consent}
            onChange={(e) => setConsent(e.target.checked)}
          />
          I am 18 or older and agree to share these details with Google for this request.
        </label>
        <div className="row">
          <button
            type="button"
            className="button small"
            disabled={!consent || loading}
            onClick={generate}
          >
            Ask Gemini
          </button>
        </div>
        {loading && <Loading>Asking Gemini, then checking its sources</Loading>}
        {unavailable && (
          <p role="status" className="notice">
            Gemini isn’t switched on here. The reasons above don’t need it.
          </p>
        )}
        {error && (
          <p role="alert" className="notice error">
            {error} Your matches aren’t affected.
          </p>
        )}
      </div>
    </details>
  );
}
