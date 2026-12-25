import { browseLink, careerLink, planLink } from "../router";
import { useStore } from "../state/store";
import { Icon } from "./Icon";
import { Save } from "./Save";

const views = [
  ["about", "About the work"],
  ["skills", "Your skills"],
  ["plan", "Learning plan"],
  ["sources", "Source records"],
] as const;
export type View = (typeof views)[number][0];

/** One career, four stops. The same head sits on every view so a student never loses their place. */
export function CareerHead({ code, title, view }: { code: string; title?: string; view: View }) {
  const { exploration, stale } = useStore();
  const match =
    !stale && exploration?.data?.suggestions.find((m) => m.occupation.occupation_id === code);
  const links: Record<View, string> = {
    about: careerLink(code),
    skills: careerLink(code, "skills"),
    plan: planLink(code),
    sources: careerLink(code, "sources"),
  };
  return (
    <header className="career-head">
      <a
        className="back always"
        href={match ? `#results/${encodeURIComponent(code)}` : browseLink()}
      >
        <Icon name="back" size={18} /> {match ? "All matches" : "All careers"}
      </a>
      <div className="row spread">
        <h1 id="career-title">{title ?? "Career"}</h1>
        {title && <Save path="bookmark" label="Bookmark career" body={{ occupation_id: code }} />}
      </div>
      <nav aria-label={title ?? "Career"} className="career-views">
        <ul>
          {views.map(([id, label]) => (
            <li key={id}>
              <a href={links[id]} aria-current={view === id ? "page" : undefined}>
                {label}
              </a>
            </li>
          ))}
        </ul>
      </nav>
    </header>
  );
}
