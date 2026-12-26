"""Check reviewed provider metadata and publish a local availability snapshot."""

import argparse
import html
import re
from concurrent.futures import ThreadPoolExecutor
from graphlib import CycleError
from http.client import HTTPException
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from backend.app.core.config import PROJECT_ROOT, get_settings
from backend.app.repositories.catalogue import CatalogueRepository
from backend.app.services.resource_matcher import (
    LOCAL,
    RESOURCES,
    REVIEWED,
    dependency_order,
    load_catalogue,
    utc_now,
    valid_ids,
)

# Some providers refuse the default Python client name. This one says what the script does.
AGENT = {"User-Agent": "resource-link-check/1.0"}


class DirectOnly(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def verify(row):
    """True or False when the page answered, None when it could not be reached."""
    try:
        with build_opener(DirectOnly()).open(
            Request(row.url, headers=AGENT), timeout=25
        ) as response:
            if response.status != 200 or response.headers.get_content_type() != "text/html":
                return False
            page = response.read(2_000_000).decode("utf8", errors="replace")
        title = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        if not title or row.title.casefold() not in " ".join(
            html.unescape(title.group(1)).casefold().split()
        ):
            return False
        if row.provider == "Saylor University":
            text = " ".join(html.unescape(re.sub("<[^>]+>", " ", page)).split())
            return (row.hours is None or f"Time: {row.hours:g} hours" in text) and (
                row.certification != "free" or "Free Certificate" in text
            )
        return True
    except HTTPError as exc:
        exc.close()
        return None if exc.code == 429 or exc.code >= 500 else False
    except ValueError:
        return False
    except (OSError, HTTPException):
        return None


def ingest(source, target, snapshot):
    catalogue = load_catalogue(source, valid_ids(snapshot))
    if not catalogue:
        raise ValueError("Empty catalogue")
    for key in catalogue:
        try:
            dependency_order(catalogue, key)
        except (CycleError, KeyError) as exc:
            raise ValueError(f"Invalid prerequisite chain for {key}") from exc
    with ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(verify, catalogue.values()))
    if all(result is None for result in results):
        raise SystemExit("No page could be reached, so nothing was changed. Check the connection.")
    for row, valid in zip(catalogue.values(), results, strict=True):
        if valid is None:
            # An outage is not evidence about the page. Its last check still stands and still ages.
            print("Not reached, last check kept:", row.id)
            continue
        row.verified_at = utc_now() if valid else None
        if not valid:
            print("Unavailable:", row.id)
    with NamedTemporaryFile(dir=target.parent, delete=False) as temp:
        temp.write(RESOURCES.dump_json(list(catalogue.values()), indent=2) + b"\n")
    Path(temp.name).replace(target)
    print(f"Verified {results.count(True)} of {len(results)} resources")
    return all(results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=REVIEWED)
    parser.add_argument(
        "--publish-reviewed",
        action="store_true",
        help="Replace reviewed project metadata instead of the local snapshot",
    )
    args = parser.parse_args()
    snapshot = CatalogueRepository(get_settings().catalogue_path).snapshot()
    target = REVIEWED if args.publish_reviewed else LOCAL
    if not ingest(PROJECT_ROOT / args.source, target, snapshot):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
