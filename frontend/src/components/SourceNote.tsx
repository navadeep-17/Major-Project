import type { OccupationSource } from "../api/careerTypes";

/** The attribution required by CC BY 4.0, with the limits of the data beside it. */
export function SourceNote({ source }: { source: OccupationSource }) {
  return (
    <aside className="source-note" aria-label="Where this information comes from">
      <p>
        Career information from the{" "}
        <a href={source.source_url}>O*NET® {source.release} Database</a>,{" "}
        {source.release_date}, {source.publisher}. It describes jobs in the United
        States. Entry rules in India and your eligibility have not been checked.
      </p>
      <p>
        Downloaded {source.retrieved_at}. Used under{" "}
        <a href={source.license_url}>CC BY 4.0</a>. This project reorganized selected
        data; USDOL/ETA has not approved, endorsed or tested these changes. O*NET® is
        a trademark of USDOL/ETA. Some observations are older than this release.
      </p>
    </aside>
  );
}
