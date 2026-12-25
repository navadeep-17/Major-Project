import type { CareerDetail, RatingObservation, SoftwareObservation } from "../../api/careerTypes";
import { Disclosure } from "../../components/Disclosure";
import { EvidenceSearch } from "../../components/EvidenceSearch";
import { count } from "../../lib/text";

const flag = (value: boolean | null) => (value === null ? "not reported" : value ? "yes" : "no");

/** The full O*NET observations for one career, for anyone who wants to check a claim. */
export function Sources({ career }: { career: CareerDetail }) {
  return (
    <div className="stack stack-lg">
      <section className="stack" aria-labelledby="search-title">
        <h2 id="search-title">Search the source text</h2>
        <EvidenceSearch occupationId={career.occupation_id} />
      </section>
      <section className="stack" aria-labelledby="records-title">
        <div>
          <h2 id="records-title">Every O*NET record for this career</h2>
          <p className="quiet">
            Code {career.occupation_id}, {career.source_file}. Interest, importance and level use
            different scales, so don’t compare them with each other. A missing value means it wasn’t
            reported, not that it doesn’t apply.
          </p>
        </div>
        <div>
          <Ratings title="Broad career interests" rows={career.career_interest_types} />
          <Ratings title="Specific interest areas" rows={career.specific_interest_areas} />
          <Ratings title="Essential skills" rows={career.essential_skills} />
          <Ratings title="Transferable skills" rows={career.transferable_skills} />
          <Ratings title="General work activities" rows={career.work_activities} />
          <Software rows={career.software_skills} />
        </div>
      </section>
    </div>
  );
}

function Ratings({ title, rows }: { title: string; rows: RatingObservation[] | null }) {
  const grouped = new Map<string, RatingObservation[]>();
  for (const row of rows ?? [])
    grouped.set(row.element_id, [...(grouped.get(row.element_id) ?? []), row]);
  return (
    <Disclosure title={title} note={grouped.size ? `${grouped.size}` : "Not reported"}>
      {!grouped.size && <p>O*NET doesn’t report this for the career.</p>}
      <ul className="observations">
        {[...grouped].map(([id, observations]) => (
          <li key={id}>
            <h3>{observations[0].name}</h3>
            <p className="quiet">{observations[0].description}</p>
            {observations.map((row) => (
              <div key={`${row.scale_id}-${row.source_row}`}>
                <p>
                  {row.scale_name} ({row.scale_id}){" "}
                  <strong>
                    {row.recommend_suppress ? "withheld, the source advises against using it" : row.value}
                  </strong>
                </p>
                <p className="fine">
                  {row.source_file}, row {row.source_row}, element {row.element_id}. Updated{" "}
                  {row.date}, {row.domain_source}. Sample {row.n ?? "not reported"}, standard error{" "}
                  {row.standard_error ?? "not reported"}, bounds {row.lower_ci_bound ?? "not reported"}{" "}
                  to {row.upper_ci_bound ?? "not reported"}. Suppression advised{" "}
                  {flag(row.recommend_suppress)}. Marked not relevant {flag(row.not_relevant)}.
                </p>
              </div>
            ))}
          </li>
        ))}
      </ul>
    </Disclosure>
  );
}

function Software({ rows }: { rows: SoftwareObservation[] | null }) {
  return (
    <Disclosure
      title="Software"
      note={rows?.length ? count(rows.length, "example") : "Not reported"}
    >
      {!rows?.length && <p>O*NET doesn’t report software for this career.</p>}
      <ul className="observations">
        {rows?.map((row) => (
          <li key={`${row.element_id}-${row.source_row}`}>
            <h3>{row.workplace_example}</h3>
            <p className="quiet">
              {row.name}. {row.description}
            </p>
            <p className="fine">
              {row.source_file}, row {row.source_row}, element {row.element_id}. Hot technology{" "}
              {flag(row.hot_technology)}, in demand {flag(row.in_demand)}. These flags come from US
              job postings and don’t promise jobs where you live.
            </p>
          </li>
        ))}
      </ul>
    </Disclosure>
  );
}
