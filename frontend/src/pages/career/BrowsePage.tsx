import { useEffect, useState, type FormEvent } from "react";
import { listCareers } from "../../api/careers";
import { Loading, Problem } from "../../components/Notice";
import { SourceNote } from "../../components/SourceNote";
import { useRemote } from "../../lib/remote";
import { count } from "../../lib/text";
import { careerLink, go } from "../../router";

const link = (q: string, page: number) =>
  `#career?${new URLSearchParams({ q, page: String(page) })}`;

export function BrowsePage({ query }: { query: URLSearchParams }) {
  const q = query.get("q") ?? "";
  const raw = Number(query.get("page") ?? 1);
  const page = Number.isInteger(raw) && raw >= 1 && raw <= 1_000_000 ? raw : 1;
  const [text, setText] = useState(q);
  useEffect(() => setText(q), [q]);
  const { data, error, loading, retry } = useRemote(`${page} ${q}`, (signal) =>
    listCareers(q, page, signal),
  );
  function search(event: FormEvent) {
    event.preventDefault();
    go(link(text.trim(), 1));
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
                <a className="button" href={link(q, Math.min(page - 1, data.total_pages))}>
                  Previous
                </a>
              ) : (
                <span />
              )}
              <span>
                Page {data.page} of {data.total_pages}
              </span>
              {data.has_next ? (
                <a className="button" href={link(q, page + 1)}>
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
  );
}
