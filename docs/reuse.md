# External code, model and dataset reuse register

Record source URL, owner, exact version/revision, license, retrieval date, modifications, purpose and attribution requirements **before** incorporating external code, pretrained artifacts, data or resource text. Check each distribution's actual license; a package's availability is not permission to reuse every associated dataset.

## Foundation dependencies

No external application/template code was copied. React, React DOM, Vite, TypeScript and the React Vite plugin are runtime/build dependencies recorded in `frontend/package.json` and its lock. FastAPI, Uvicorn, Pydantic, Pydantic Settings and development tooling are recorded in `pyproject.toml` and `requirements-dev.lock`. Dependency licenses remain with their respective distributions; no project-wide license has been selected by the author yet.

Official references consulted for implementation:

- [Vite setup and Node requirements](https://vite.dev/guide/)
- [FastAPI CORS configuration](https://fastapi.tiangolo.com/tutorial/cors/)
- [Node official distributions/checksums](https://nodejs.org/dist/)
- [Python Package Index](https://pypi.org/) and [npm registry](https://registry.npmjs.org/) for version resolution.

The compass icon and CSS are local project assets. The interface uses Overpass, copyright 2021 The Overpass Project Authors, from [RedHatOfficial/Overpass](https://github.com/RedHatOfficial/Overpass) under the [SIL Open Font License 1.1](../frontend/src/styles/fonts/overpass-OFL.txt). A Latin subset is served locally. There are no remote font or image requests. `data/demo/profile.example.json` is a deliberately synthetic, non-personal validation fixture created for this repository.

## Learning resources

`data/resources/reviewed.json` links to 62 public pages from 28 sites. It stores titles, addresses, facts the page states (hours, cost, certificate) and activities written for this project. No course content is copied. On 2026-12-25 every link answered directly and its title matched. Which skill a page teaches is the reviewer's judgement.

## Reuse checks by asset type

| Asset | Required record before use |
| --- | --- |
| Sentence Transformer model | Hub/source URL, exact revision, model card, license, domain limitations |
| Evidence/resource content | Canonical URL, publisher, rights, retrieval/verification dates, excerpt policy |
| Student–career labels | Consent/access approval, provenance, protected storage location, label protocol |
| GCN/GMF reference code | Original paper and code, exact revision, license, modifications |

The [pinned encoder](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/semantic_graph_recommendations.md), [reviewed resource metadata](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/learning_plans.md), [SCIBS authorization record](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/evaluation/acquisition.md) and [literature review](dissertation.md) document the distinct uses. The study data and trained weights remain private. The academic figures use original Mermaid sources rendered with Mermaid 11 and browser screenshots of the project.

## Incorporated data: O*NET® 31.0 Database

Owner/source: U.S. Department of Labor, Employment and Training Administration (USDOL/ETA); developed by the National Center for O*NET Development. Release: August 2026; downloaded 2026-10-11 from the [official text ZIP](https://www.onetcenter.org/dl_files/database/db_31_0_text.zip). Observed SHA-256: `6883548adf5fde64cf6f801b35d15519c9225f2732c3cab0e281c652d16b23a9`. This is a project-recorded checksum, not a claimed publisher signature.

The [database terms](https://www.onetcenter.org/license_db.html) permit copying/adaptation under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/), requiring source/version credit, a license link and indication of modifications. The database license does not grant rights to career-exploration instruments or arbitrary website content. No questionnaire or Interest Profiler instrument was copied. Developer registration is optional.

Attribution carried in every generated manifest: contains information from the O*NET 31.0 Database by USDOL/ETA, used under CC BY 4.0; O*NET® is a trademark of USDOL/ETA. This project normalized and reorganized selected files; USDOL/ETA has not approved, endorsed or tested the modifications. See [selected tables and transformations](https://github.com/navadeep-17/Major-Project/blob/8514cfe487a5445526dd615a8b9f3d47231ab086/docs/occupation_import.md). Source archive and derived catalogue are local ignored files. Synthetic fixtures were authored for parser testing and contain no source excerpts or personal information. The one exception is `backend/tests/fixtures/narrative.json`, which quotes short O*NET 31.0 statements under the same licence to test the check on Gemini text.

## Evidence retrieval

The evidence corpus reorganizes only the O*NET facts already covered by
the reviewed licence above, preserving source and observation references.
No external webpages, student documents or unreviewed learning resources
are copied. Chroma is an optional dependency (`retrieval` group); local
vector indexing uses the same pinned encoder as the semantic graph
milestone. [Chroma collection configuration reference](https://cookbook.chromadb.dev/core/configuration/).
