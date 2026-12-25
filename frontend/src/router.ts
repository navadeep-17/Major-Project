import { useEffect, useState } from "react";

export interface Route {
  page: string;
  /** Path parts after the page name, already decoded. */
  parts: string[];
  query: URLSearchParams;
}

let browse = "#career";
/** The last careers list the student looked at, search and page included. */
export const browseLink = () => browse;

function read(): Route {
  const [path, search = ""] = window.location.hash.slice(1).split("?");
  const [page = "", ...rest] = path.split("/");
  const parts = rest.map((part) => {
    try {
      return decodeURIComponent(part);
    } catch {
      return part; // The backend answers with a clear unknown-ID state.
    }
  });
  if (page === "career" && !rest.length) browse = window.location.hash;
  return { page: page || "home", parts, query: new URLSearchParams(search) };
}

/** Hash routes keep every screen linkable without a server rewrite or a router package. */
export function useRoute() {
  const [route, setRoute] = useState(read);
  useEffect(() => {
    const update = () => setRoute(read());
    window.addEventListener("hashchange", update);
    return () => window.removeEventListener("hashchange", update);
  }, []);
  return route;
}

export const go = (hash: string) => {
  window.location.hash = hash;
};

export const careerLink = (code: string, view?: "skills" | "sources") =>
  `#career/${encodeURIComponent(code)}${view ? "/" + view : ""}`;
export const planLink = (code: string) =>
  `#learning-plan/${encodeURIComponent(code)}`;
