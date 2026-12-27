import {
  createContext,
  useCallback,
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
import type { Roadmap } from "../api/roadmap";
import type { ContextChoice, StudentProfile, StudentSkill } from "../api/types";
import { AccountContext } from "./account";
import {
  emptyDraft,
  findSkill,
  forRanking,
  fromProfile,
  MAX_CONTEXTS,
  MAX_SKILLS,
  mergeAdditions,
  nextId,
  rankingKey,
  sameAnswers,
  toProfile,
  withLines,
  type Details,
  type Draft,
  type SkillEntry,
} from "./draft";

/** What the last ranking was asked, and what came back. */
interface Exploration {
  key: string;
  profile: StudentProfile;
  data?: Matches;
  error?: string;
}

/** The last learning plan and the choices behind it, kept while the student visits other pages. */
interface KeptPlan {
  code: string;
  title: string;
  generation: string;
  /** The answers the goals were offered for. */
  skills: string;
  values: [string, string][];
  result: Roadmap | null;
}

interface Filters {
  family: string;
  zone: string;
}
const noFilters: Filters = { family: "", zone: "" };

interface Store {
  draft: Draft;
  /** The current answers in the shape the server accepts. */
  profile: StudentProfile;
  /** True while nothing has been filled in. */
  empty: boolean;
  /** False when the list is full and the skill isn't on it yet. */
  putSkill: (skill: StudentSkill) => boolean;
  patchSkill: (id: number, patch: Partial<StudentSkill>) => void;
  removeSkill: (skill: SkillEntry) => void;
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
  /** Add confirmed answers and refresh the matches they were asked about, in one step. */
  answer: (skills: StudentSkill[], contexts: ContextChoice[]) => boolean;
  retry: () => void;
  picked: string[];
  togglePick: (code: string) => void;
  /** Filters on the list of matches. They last until the next ranking. */
  filters: Filters;
  setFilters: (next: Filters) => void;
  plan: React.RefObject<KeptPlan | null>;
  /** What has been saved to the account since it was last changed there. */
  saved: ReadonlySet<string>;
  markSaved: (request: string) => void;
  forgetSaved: () => void;
  /** Answers from an account whose student went away. They come back when that student signs in. */
  hidden: boolean;
}

const StoreContext = createContext<Store | null>(null);
export const useStore = () => useContext(StoreContext)!;
export const MAX_COMPARE = 3;

const nothing = toProfile(emptyDraft);

/** Everything here lives in memory. Refreshing the page clears it unless the student saved it. */
export function StoreProvider({ children }: { children: ReactNode }) {
  const [draft, commit] = useState<Draft>(emptyDraft);
  const setDraft = (next: Draft | ((current: Draft) => Draft)) =>
    commit((current) => withLines(typeof next === "function" ? next(current) : next));
  const [staged, stage] = useState<Concept | null>(null);
  const [exploration, setExploration] = useState<Exploration | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [filters, setFilters] = useState(noFilters);
  const active = useRef<AbortController | null>(null);
  const plan = useRef<KeptPlan | null>(null);
  const [saved, setSaved] = useState<ReadonlySet<string>>(new Set());
  // The account these answers were loaded from or saved to.
  const [owner, setOwner] = useState<string | null>(null);
  const [held, setHeld] = useState<{ owner: string; draft: Draft } | null>(null);
  const { session, ended } = useContext(AccountContext);
  const user = session?.username ?? null;
  useEffect(() => () => active.current?.abort(), []);

  const profile = useMemo(() => toProfile(draft), [draft]);
  const key = useMemo(() => rankingKey(profile), [profile]);
  const empty = useMemo(() => sameAnswers(profile, nothing), [profile]);

  const clear = useCallback(() => {
    active.current?.abort();
    plan.current = null;
    commit(emptyDraft);
    setExploration(null);
    setPicked([]);
    setFilters(noFilters);
    setSaved(new Set());
    setOwner(null);
    stage(null);
  }, []);
  // An absent student's saved answers must not stay on a shared screen, and mustn't be lost either.
  useEffect(() => {
    if (ended !== "idle" || !owner) return;
    setHeld({ owner, draft });
    clear();
    // Only the moment the session ends matters here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ended]);
  useEffect(() => {
    if (!user) return;
    if (owner && owner !== user) clear();
    if (!held) return;
    setHeld(null);
    if (
      held.owner === user &&
      (empty ||
        confirm("Bring back the answers you had before? They will replace the ones here now."))
    ) {
      commit(held.draft);
      setOwner(user);
    }
    // Only a change of student matters here.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [user]);

  async function rank(key: string, profile: StudentProfile) {
    active.current?.abort();
    const controller = new AbortController();
    active.current = controller;
    setExploration({ key, profile });
    setPicked([]);
    setFilters(noFilters);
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
              ? "We can’t reach the server right now."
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
    empty,
    putSkill: (skill) => {
      if (draft.skills.length >= MAX_SKILLS && !findSkill(draft.skills, skill)) return false;
      setDraft((d) => {
        const existing = findSkill(d.skills, skill);
        if (!existing && d.skills.length >= MAX_SKILLS) return d;
        const skills: SkillEntry[] = existing
          ? d.skills.map((s) => (s.id === existing.id ? { ...skill, id: s.id, line: s.line } : s))
          : [...d.skills, { ...skill, id: nextId(d.skills) }];
        return { ...d, skills };
      });
      return true;
    },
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
    // The number alone may have passed to a newer skill by now.
    removeSkill: ({ id, name }) =>
      setDraft((d) => ({ ...d, skills: d.skills.filter((s) => s.id !== id || s.name !== name) })),
    setContexts: (contexts) => setDraft((d) => ({ ...d, contexts })),
    setDetails: (patch) =>
      setDraft((d) => ({ ...d, details: { ...d.details, ...patch } })),
    merge: (changes) => setDraft(mergeAdditions(draft, changes)),
    load: (saved) => {
      setDraft(fromProfile(saved));
      setOwner(user);
    },
    clear,
    staged,
    stage,
    exploration,
    stale: !!exploration && exploration.key !== key,
    explore: async () => {
      const validated = await validateProfile(profile);
      void rank(key, forRanking(validated.profile));
    },
    answer: (skills, contexts) => {
      const kept = draft.skills.filter((s) => !skills.some((n) => findSkill([s], n)));
      // Commit the whole update or none of it. Never rank a truncated answer set.
      const combined = [...draft.contexts, ...contexts];
      if (kept.length + skills.length > MAX_SKILLS || combined.length > MAX_CONTEXTS)
        return false;
      for (const skill of skills) {
        kept.push({ ...skill, id: nextId([...draft.skills, ...kept]) });
      }
      const next = withLines({ ...draft, skills: kept, contexts: combined });
      const answers = toProfile(next);
      commit(next);
      void rank(rankingKey(answers), forRanking(answers));
      return true;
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
    filters,
    setFilters,
    plan,
    saved,
    markSaved: (request) => {
      // The account holds one profile, so an earlier version is no longer the saved one.
      const replaced = (old: string) => request.startsWith("profile{") && old.startsWith("profile{");
      setSaved((all) => new Set([...all].filter((old) => !replaced(old))).add(request));
      setOwner(user);
    },
    forgetSaved: () => setSaved(new Set()),
    hidden: !!held,
  };
  return <StoreContext value={store}>{children}</StoreContext>;
}

export const lineColour = (skill: SkillEntry | undefined) =>
  skill?.line ? `var(--line-${skill.line})` : "var(--line-other)";
