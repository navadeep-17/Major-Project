import { getCareer } from "../../api/careers";
import { careerContext } from "../../api/preparation";
import { CareerHead } from "../../components/CareerHead";
import { Loading, Problem } from "../../components/Notice";
import { SourceNote } from "../../components/SourceNote";
import { useRemote } from "../../lib/remote";
import { About } from "./About";
import { SkillStanding } from "./SkillStanding";
import { Sources } from "./Sources";

export function CareerPage({ code, view }: { code: string; view?: string }) {
  const { data, error, loading, retry } = useRemote(code, (signal) => getCareer(code, signal));
  const context = useRemote(code, (signal) => careerContext(code, signal));
  const current = view === "skills" || view === "sources" ? view : "about";
  const career = data?.career;
  if (error)
    return (
      <div className="page">
        <header className="page-head">
          <h1>This career didn’t load</h1>
        </header>
        <Problem title={error} retry={retry}>
          <p>
            You can also <a href="#career">browse all careers</a>.
          </p>
        </Problem>
      </div>
    );
  return (
    <div className="page career">
      <CareerHead code={code} title={career?.title} view={current} />
      {loading && <Loading>Loading this career</Loading>}
      {career && (
        <>
          {current === "about" && <About career={career} context={context} />}
          {current === "skills" && <SkillStanding career={career} generation={data.generation} />}
          {current === "sources" && <Sources career={career} />}
          <SourceNote source={career.source} />
        </>
      )}
    </div>
  );
}
