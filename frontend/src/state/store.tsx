import {
  createContext,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { validateProfile } from "../api/client";
import type { Concept } from "../api/concepts";
import { rankCareers, type Matches } from "../api/matches";
import type { Additions } from "../api/resumes";
import type { ContextChoice, StudentProfile, StudentSkill } from "../api/types";
import {
  emptyDraft,
  findSkill,
  forRanking,
  fromProfile,
  mergeAdditions,
  nextId,
  toProfile,
  withLines,
  type Details,
  type Draft,
  type SkillEntry,
} from "./draft";

/** What the last ranking was asked, and what came back. */
export interface Exploration {
  key: string;
  profile: StudentProfile;
  data?: Matches;
  error?: string;
}

interface Store {
  draft: Draft;
  /** The current answers in the shape the server accepts. */
  profile: StudentProfile;
  putSkill: (skill: StudentSkill) => void;
  patchSkill: (id: number, patch: Partial<StudentSkill>) => void;
  removeSkill: (id: number) => void;
  setContexts: (next: ContextChoice[]) => void;
  setDetails: (patch: Partial<Details>) => void;
  merge: (changes: Additions) => void;
  load: (profile: StudentProfile) => void;
  clear: () => void;
  /** A concept picked on the home page, waiting for the student to confirm it. */
  staged: Concept | null;
  stage: (concept: Concept | null) => void;
  exploration: Exploration | null;
  /** True when the answers that affect matching changed after the last ranking. */
  stale: boolean;
  explore: () => Promise<void>;
  retry: () => void;
  picked: string[];
  togglePick: (code: string) => void;
}

const StoreContext = createContext<Store | null>(null);
export const useStore = () => useContext(StoreContext)!;
export const MAX_COMPARE = 3;

const rankingKey = (profile: StudentProfile) => JSON.stringify(forRanking(profile));

/** Everything here lives in memory. Refreshing the page clears it unless the student saved it. */
export function StoreProvider({ children }: { children: ReactNode }) {
  const [draft, commit] = useState<Draft>(emptyDraft);
  const setDraft = (next: Draft | ((current: Draft) => Draft)) =>
    commit((current) => withLines(typeof next === "function" ? next(current) : next));
  const [staged, stage] = useState<Concept | null>(null);
  const [exploration, setExploration] = useState<Exploration | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);

  const profile = useMemo(() => toProfile(draft), [draft]);
  const key = useMemo(() => rankingKey(profile), [profile]);

  async function rank(key: string, profile: StudentProfile) {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setExploration({ key, profile });
    setPicked([]);
    try {
      const data = await rankCareers(profile, controller.signal);
      if (!controller.signal.aborted) setExploration({ key, profile, data });
    } catch (error) {
      if (!controller.signal.aborted)
        setExploration({
          key,
          profile,
          error:
            error instanceof TypeError
              ? "The matching service can’t be reached."
              : error instanceof DOMException
                ? "Matching is taking too long."
                : error instanceof Error
                  ? error.message
                  : "Your matches couldn’t be loaded.",
        });
    }
  }

  const store: Store = {
    draft,
    profile,
    putSkill: (skill) =>
      setDraft((d) => {
        const existing = findSkill(d.skills, skill);
        const skills: SkillEntry[] = existing
          ? d.skills.map((s) => (s.id === existing.id ? { ...skill, id: s.id, line: s.line } : s))
          : [...d.skills, { ...skill, id: nextId(d.skills) }];
        return { ...d, skills };
      }),
    patchSkill: (id, patch) =>
      setDraft((d) => ({
        ...d,
        skills: d.skills.map((s) => {
          if (s.id !== id) return s;
          const next = { ...s, ...patch };
          // A comfort level only makes sense for a skill the student says they have.
          return next.possession === "has_skill" ? next : { ...next, proficiency: "unknown" };
        }),
      })),
    removeSkill: (id) =>
      setDraft((d) => ({ ...d, skills: d.skills.filter((s) => s.id !== id) })),
    setContexts: (contexts) => setDraft((d) => ({ ...d, contexts })),
    setDetails: (patch) =>
      setDraft((d) => ({ ...d, details: { ...d.details, ...patch } })),
    merge: (changes) => setDraft(mergeAdditions(draft, changes)),
    load: (saved) => setDraft(fromProfile(saved)),
    clear: () => {
      active.current?.abort();
      setDraft(emptyDraft);
      setExploration(null);
      stage(null);
    },
    staged,
    stage,
    exploration,
    stale: !!exploration && exploration.key !== key,
    explore: async () => {
      const validated = await validateProfile(profile);
      void rank(key, forRanking(validated.profile));
    },
    retry: () => {
      if (exploration) void rank(exploration.key, exploration.profile);
    },
    picked,
    togglePick: (code) =>
      setPicked((codes) =>
        codes.includes(code)
          ? codes.filter((c) => c !== code)
          : [...codes, code].slice(0, MAX_COMPARE),
      ),
  };
  return <StoreContext value={store}>{children}</StoreContext>;
}

export const lineColour = (skill: SkillEntry | undefined) =>
  skill?.line ? `var(--line-${skill.line})` : "var(--line-other)";
