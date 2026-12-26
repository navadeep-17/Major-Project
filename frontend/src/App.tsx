import { useEffect, useRef } from "react";
import { Icon } from "./components/Icon";
import { PageGuard } from "./components/PageGuard";
import { SessionEnded } from "./components/SessionEnded";
import { AccountPage } from "./pages/account/AccountPage";
import { BrowsePage } from "./pages/career/BrowsePage";
import { CareerPage } from "./pages/career/CareerPage";
import { HomePage } from "./pages/home/HomePage";
import { InspectPage } from "./pages/inspect/InspectPage";
import { ComparePage } from "./pages/matches/ComparePage";
import { MatchesPage } from "./pages/matches/MatchesPage";
import { PlanIndex, PlanPage } from "./pages/plan/PlanPage";
import { ProfilePage } from "./pages/profile/ProfilePage";
import { useRoute, type Route } from "./router";

const navigation = [
  { id: "profile", label: "My profile" },
  { id: "results", label: "Matches" },
  { id: "career", label: "Careers" },
  { id: "learning-plan", label: "Learning plan" },
  { id: "dashboard", label: "Account" },
] as const;

const titles: Record<string, string> = {
  home: "Career Compass",
  profile: "My profile",
  results: "Matches",
  compare: "Compare careers",
  career: "Careers",
  "learning-plan": "Learning plan",
  dashboard: "Account",
  inspect: "How matches are calculated",
};

function Page({ route }: { route: Route }) {
  const [first, second] = route.parts;
  switch (route.page) {
    case "home":
      return <HomePage />;
    case "profile":
      return <ProfilePage start={first} />;
    case "results":
      return <MatchesPage selected={first} />;
    case "compare":
      return <ComparePage codes={(first ?? "").split(",").filter(Boolean)} />;
    case "career":
      return first ? (
        <CareerPage key={first} code={first} view={second} />
      ) : (
        <BrowsePage query={route.query} />
      );
    case "learning-plan":
      return first ? <PlanPage key={first} code={first} /> : <PlanIndex />;
    case "dashboard":
      return <AccountPage />;
    case "inspect":
      return <InspectPage code={first} />;
    default:
      return (
        <div className="page">
          <div className="page-head">
            <h1>Page not found</h1>
            <p>The link may be old or mistyped.</p>
          </div>
          <a className="button primary" href="#home">
            Go to the start page
          </a>
        </div>
      );
  }
}

export default function App() {
  const route = useRoute();
  const main = useRef<HTMLElement>(null);
  const first = useRef(true);
  const section = route.page === "compare" ? "results" : route.page;
  useEffect(() => {
    const title = Object.hasOwn(titles, route.page) ? titles[route.page] : "Page not found";
    document.title = route.page === "home" ? title : `${title} | Career Compass`;
    if (first.current) {
      first.current = false;
      return;
    }
    // Moving between screens starts at the top. Changes inside one screen manage their own focus.
    // A screen that already chose where to put focus keeps it.
    if (!main.current?.contains(document.activeElement))
      main.current?.focus({ preventScroll: true });
    window.scrollTo(0, 0);
  }, [
    route.page,
    route.page === "results" ? "" : route.parts[0],
    // Skills and the learning plan are separate views of one career.
    route.page === "career" ? route.parts[1] : "",
    // The next page of careers starts at its top too.
    route.page === "career" && !route.parts[0] ? (route.query.get("page") ?? "1") : "",
  ]);

  return (
    <>
      <a
        className="skip-link"
        href="#main-content"
        onClick={(event) => {
          event.preventDefault();
          main.current?.focus();
        }}
      >
        Skip to content
      </a>
      <header className="site-header">
        <div className="site-bar">
          <a href="#home" className="wordmark">
            <Icon name="mark" size={30} />
            Career Compass
          </a>
          <nav aria-label="Main">
            <ul>
              {navigation.map((item) => (
                <li key={item.id}>
                  <a
                    href={`#${item.id}`}
                    aria-current={section === item.id ? "page" : undefined}
                  >
                    {item.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
        </div>
      </header>
      <main id="main-content" ref={main} tabIndex={-1}>
        <SessionEnded />
        <PageGuard at={route.page + "/" + route.parts.join("/") + "?" + route.query}>
          <Page route={route} />
        </PageGuard>
      </main>
      <footer className="site-footer">
        <div>
          <p>
            Career information comes from O*NET and describes jobs in the United States. Check
            qualifications and licences where you plan to work.
          </p>
          <a href="#inspect">How matches are calculated</a>
        </div>
      </footer>
    </>
  );
}
