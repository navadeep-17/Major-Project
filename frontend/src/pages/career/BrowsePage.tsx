import { useEffect, useState, type FormEvent } from "react";
import { listCareers } from "../../api/careers";
import type { CareerListResponse } from "../../api/careerTypes";
import { Loading, Problem } from "../../components/Notice";
import { SourceNote } from "../../components/SourceNote";
import { useRemote } from "../../lib/remote";
import { count } from "../../lib/text";
import { careerLink, go } from "../../router";

const link = (q: string, family: string, page = 1) =>
  `#career?${new URLSearchParams({ q, ...(family && { family }), page: String(page) })}`;

export function BrowsePage({ query }: { query: URLSearchParams }) {
  const q = query.get("q") ?? "";
  const asked = query.get("family") ?? "";
  const family = /^\d\d$/.test(asked) ? asked : "";
  const raw = Number(query.get("page") ?? 1);
  const page = Number.isInteger(raw) && raw >= 1 && raw <= 1_000_000 ? raw : 1;
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);
  const { data, error, loading, retry } = useRemote(`${page} ${family} ${q}`, (signal) =>
    listCareers(q, family, page, signal),
  );
  const chosen = data?.families.find((f) => f.code === family);
  // The families stay in place while the next page of careers loads.
  const [families, setFamilies] = useState<CareerListResponse["families"]>([]);
  useEffect(() => {
    if (data) setFamilies(data.families);
  }, [data]);
  function search(event: FormEvent) {
    event.preventDefault();
    go(link(text.trim(), ""));
  }
  return (
    <div className="page browse">
      <header className="page-head">
        <h1>Browse careers</h1>
        <p>Look up any career, whether or not it’s in your matches.</p>
      </header>
      <form className="search" role="search" onSubmit={search}>
        <label className="field">
          Job title or O*NET code
          <input
            id="career-query"
            type="search"
            value={text}
            onChange={(event) => setText(event.target.value)}
            maxLength={120}
            placeholder="Nurse, artist, farmer"
          />
        </label>
        <button className="button primary" type="submit">
          Search
        </button>
      </form>
      <div className="browse-body">
        {families.length > 0 && (
          <>
            <nav className="families" aria-labelledby="families-title">
              <h2 id="families-title">Career families</h2>
              <ul>
                <li>
                  <a href={link(q, "")} aria-current={!family ? "true" : undefined}>
                    <span>All families</span>
                    <span>
                      {families.reduce((all, f) => all + f.count, 0).toLocaleString("en")}
                    </span>
                  </a>
                </li>
                {families.map((f) => (
                  <li key={f.code}>
                    <a href={link(q, f.code)} aria-current={family === f.code ? "true" : undefined}>
                      <span>{f.title}</span>
                      <span>{f.count}</span>
                    </a>
                  </li>
                ))}
              </ul>
            </nav>
            <label className="field family-choice">
              Career family
              <select value={family} onChange={(e) => go(link(q, e.target.value))}>
                <option value="">All families</option>
                {families.map((f) => (
                  <option key={f.code} value={f.code}>
                    {f.title} ({f.count})
                  </option>
                ))}
              </select>
            </label>
          </>
        )}
        <div className="browse-results">
          {loading && <Loading>Loading careers</Loading>}
          {error && (
            <Problem title="Careers didn’t load" retry={retry}>
              {error}
            </Problem>
          )}
          {data && (
            <>
              <p role="status" className="quiet">
                {count(data.total, "career")}
                {chosen && ` in ${chosen.title}`}
                {data.query ? ` matching “${data.query}”` : ", A to Z"}
              </p>
              {data.items.length ? (
                <ul className="career-list">
                  {data.items.map((item) => (
                    <li key={item.occupation_id}>
                      <h2>
                        <a href={careerLink(item.occupation_id)}>{item.title}</a>
                      </h2>
                      <p>{item.description ?? "Not described in this source."}</p>
                    </li>
                  ))}
                </ul>
              ) : (
                <div className="notice">
                  <h2>{data.total ? "Nothing on this page" : "No careers found"}</h2>
                  <p>Try a broader word such as “design” or “health”.</p>
                  <div className="row">
                    <a className="button small" href="#career">
                      Show all careers
                    </a>
                  </div>
                </div>
              )}
              {data.total_pages > 1 && (
                <nav aria-label="Pages" className="pages">
                  {data.has_previous ? (
                    <a
                      className="button"
                      href={link(q, family, Math.min(page - 1, data.total_pages))}
                    >
                      Previous
                    </a>
                  ) : (
                    <span />
                  )}
                  <span>
                    Page {data.page} of {data.total_pages}
                  </span>
                  {data.has_next ? (
                    <a className="button" href={link(q, family, page + 1)}>
                      Next
                    </a>
                  ) : (
                    <span />
                  )}
                </nav>
              )}
              <SourceNote source={data.source} />
            </>
          )}
        </div>
      </div>
    </div>
  );
}
