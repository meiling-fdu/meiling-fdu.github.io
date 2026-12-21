"""Build a small homepage snapshot from one successful public Pages release."""

import argparse
from collections import Counter
from datetime import datetime
from http.client import HTTPException
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
import time
import unicodedata
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = "meiling-fdu/synthetic-image-research-map"
SITE = "https://meiling-fdu.github.io/synthetic-image-research-map/"
SNAPSHOT = Path(__file__).resolve().parents[1] / "assets/data/research-map-stats.json"
FIELDS = ("papers", "published_papers", "paper_institution_links")
PAPERS = "mixed_candidate_and_curated_preview_papers"
LINKS = "mixed_candidate_and_curated_public_preview"
CONTEXT = {
    "institution_aliases": list, "canonical_institution_search_index": dict,
    "institution_id_redirects": dict, "institution_hierarchy": list,
    "institution_search_relationships": list,
}
TYPES = {"conference", "journal", "book"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique_keys(items):
    obj = dict(items)
    require(len(items) == len(obj), "duplicate JSON key")
    return obj


def parse(raw):
    def invalid(_):
        raise ValueError("invalid JSON constant")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique_keys, parse_constant=invalid)


def download(url, limit=64 * 1024 * 1024):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": "homepage-map-sync"}), timeout=25) as r:
                require(r.status == 200, "unexpected or partial HTTP response")
                raw = r.read(limit + 1)
                require(len(raw) <= limit, "download exceeds size limit")
                require(r.headers.get("Content-Length", str(len(raw))) == str(len(raw)),
                        "truncated download")
                return raw
        except HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == 2:
                raise
        except (OSError, HTTPException):
            if attempt == 2:
                raise
        time.sleep(2 ** attempt)


def deployments(path):
    endpoint = f"repos/{REPO}/deployments{path}"
    # gh handles the local login or Actions token. Never send it to the raw file host.
    try:
        reply = subprocess.run(["gh", "api", "--hostname", "github.com", endpoint],
                               capture_output=True, timeout=25, check=True)
    except (FileNotFoundError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return parse(download("https://api.github.com/" + endpoint, 1024 * 1024))
    return parse(reply.stdout)


def check_source(sha, timestamp):
    require(isinstance(sha, str) and re.fullmatch("[0-9a-f]{40}", sha), "invalid commit")
    require(isinstance(timestamp, str) and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", timestamp),
            "expected a UTC timestamp")
    datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")


def release():
    # GitHub lists deployments and their statuses newest first. Never fall back to HEAD.
    candidates = deployments("?environment=github-pages&per_page=10")
    require(isinstance(candidates, list), "invalid deployment response")
    for entry in candidates:
        require(isinstance(entry, dict) and entry["environment"] == "github-pages"
                and type(entry["id"]) is int, "invalid Pages deployment")
        states = deployments(f"/{entry['id']}/statuses?per_page=1")
        require(isinstance(states, list), "invalid deployment statuses")
        if not states or states[0]["state"] in ("pending", "queued", "in_progress", "failure", "error"):
            continue
        state = states[0]
        require(entry["ref"] == "main" and state["state"] == "success"
                and state["environment_url"] == SITE, "cannot verify current Pages release")
        check_source(entry["sha"], state["created_at"])
        return entry["sha"], state["created_at"]
    raise ValueError("no successful public deployment found")


def check_classifier(source):
    # Stop for review if the upstream eligibility rule changes. Never execute app.js.
    expected = '''
    function isFormallyPublished(paper) {
      if (paper?.publication_status === "accepted") return false;
      const publicationType = String(paper?.publication_type || "").trim().toLocaleLowerCase();
      return publicationType === "conference" || publicationType === "journal"
        || publicationType === "book";
    }'''
    require(" ".join(expected.split()) in " ".join(source.decode("utf-8").split()),
            "review upstream isFormallyPublished before syncing")


def records(export, kind):
    require(isinstance(export, dict) and export.keys() == {*CONTEXT, "metadata", "records"},
            "unexpected public export schema")
    meta = export["metadata"]
    require(isinstance(meta, dict) and meta["dataset_type"] == kind
            and meta["venue_type_order"] == ["conference", "journal", "preprint", "book"],
            "unexpected dataset or publication categories")
    require(all(isinstance(export[key], cls) for key, cls in CONTEXT.items()),
            "incomplete institutional context")
    rows = export["records"]
    require(isinstance(rows, list) and rows and all(isinstance(r, dict) for r in rows),
            "missing or invalid records")
    return rows


def clean(value):
    require(isinstance(value, str) and value.strip(), "missing or invalid text")
    return " ".join(value.split())


def identifiers(row):
    # Some public papers have no paper_id. Index the runtime compiler's alternate keys too.
    keys = []
    for field in ("paper_id", "doi", "openalex_url", "arxiv_id"):
        value = row.get(field, "")
        require(isinstance(value, str), "invalid identifier")
        value = value.strip().casefold()
        if value:
            if field == "doi":
                value = re.sub(r"^(?:doi:\s*|https?://(?:dx\.)?doi\.org/)", "", value)
                require(re.fullmatch(r"10\.\d{4,9}/\S+", value), "invalid DOI")
            elif field == "openalex_url":
                value = value.rstrip("/")
                require(re.fullmatch(r"https://openalex.org/w\d+", value), "invalid OpenAlex URL")
            elif field == "arxiv_id":
                value = re.sub(r"^arxiv:\s*", "", value)
                require(re.fullmatch(r"(?:\d{4}\.\d{4,5}|[\w.-]+/\d{7})(?:v\d+)?", value),
                        "invalid arXiv ID")
            keys.append((field, value))
    require(keys, "missing stable paper identity")
    return keys


def classification(row):
    kind = clean(row["publication_type"]).lower()
    status = row.get("publication_status", "")
    require(row["in_scope"] is True and kind in TYPES | {"preprint"}
            and status in ("", "accepted", "published", "preprint"), "unknown paper classification")
    return clean(row["title"]), kind, status


def authors(names):
    require(isinstance(names, list) and names, "invalid institution authors")
    normalized = set()
    for name in names:
        parts = [p.strip() for p in clean(name).split(",")]
        if len(parts) > 1 and not all(" " in part for part in parts):
            parts = [" ".join(parts[1:] + parts[:1])]
        for part in parts:
            text = unicodedata.normalize("NFKC", part).casefold()
            normalized.add(" ".join(re.findall(r"\w+", text)))
    require("" not in normalized, "empty author")
    return frozenset(normalized)


def calculate(paper_export, link_export):
    papers = records(paper_export, PAPERS)
    links = records(link_export, LINKS)
    stamp = paper_export["metadata"]["public_preview_generated_at"]
    datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    require(stamp == link_export["metadata"]["public_preview_generated_at"]
            and all(paper_export[k] == link_export[k] for k in CONTEXT), "inconsistent exports")

    index, published = {}, 0
    for i, paper in enumerate(papers):
        for key in identifiers(paper):
            require(key not in index, "duplicate paper identity")
            index[key] = i
        _, kind, status = classification(paper)
        published += kind in TYPES and status != "accepted"

    ids, relationships, counts = set(), set(), Counter()
    for row in links:
        key = clean(row["id"])
        require(key not in ids, "duplicate map record")
        ids.add(key)
        matches = {index.get(k) for k in identifiers(row)}
        require(None not in matches and len(matches) == 1, "orphan or conflicting relationship")
        i = matches.pop()
        require(classification(row) == classification(papers[i]), "paper metadata mismatch")
        for field, bound in (("latitude", 90), ("longitude", 180)):
            require(type(row[field]) in (int, float) and abs(row[field]) <= bound, "invalid position")
        location = row.get("location_id", "")
        require(isinstance(location, str), "invalid location")
        # public_relationship_key includes location and the entire associated author set.
        relation = (i, clean(row["institution_id"]).casefold(), location.strip().casefold(),
                    authors(row["institution_authors"]))
        require(relation not in relationships, "duplicate public relationship")
        relationships.add(relation)
        counts[i] += 1

    for i, paper in enumerate(papers):
        require(type(paper["map_record_count"]) is int and paper["map_record_count"] == counts[i]
                and paper["has_map_location"] is bool(counts[i]), "incomplete map coverage")
    return dict(papers=len(papers), published_papers=published, paper_institution_links=len(links))


def validate(data):
    require(isinstance(data, dict) and data.keys() == {*FIELDS, "schema_version", "source_commit", "updated_at"}
            and type(data["schema_version"]) is int and data["schema_version"] == 1, "snapshot schema")
    check_source(data["source_commit"], data["updated_at"])
    require(all(type(data[k]) is int and 0 < data[k] <= 2**53 - 1 for k in FIELDS)
            and data["published_papers"] <= data["papers"], "invalid totals or empty corpus")


def sync(path, dry_run=False):
    sha, timestamp = release()
    base = f"https://raw.githubusercontent.com/{REPO}/{sha}/web/"
    check_classifier(download(base + "app.js", 8 * 1024 * 1024))
    totals = calculate(parse(download(base + "data/public_preview_papers.json")),
                       parse(download(base + "data/public_preview_map_data.json")))
    data = dict(schema_version=1, **totals, source_commit=sha, updated_at=timestamp)
    validate(data)
    if path.exists():
        old = parse(path.read_bytes())
        validate(old)
        if all(old[k] == totals[k] for k in FIELDS):
            return "unchanged", data
        require(old["source_commit"] != sha and old["updated_at"] < timestamp,
                "stale release or conflicting immutable data")
        require(all(totals[k] * 10 >= old[k] * 9 for k in FIELDS),
                "over 10% reduction in a metric; review the public release")
    if dry_run:
        return "would update", data

    raw = json.dumps(data, indent=2, allow_nan=False) + "\n"
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as tmp:
        try:
            tmp.write(raw)
            tmp.flush()
            os.fsync(tmp.fileno())
            tmp.close()
            os.chmod(tmp.name, 0o644)
            os.replace(tmp.name, path)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return "updated", data


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="validate only")
    args = parser.parse_args()
    try:
        result, snapshot = sync(SNAPSHOT, args.dry_run)
    except (KeyError, ValueError, TypeError, OSError, HTTPException) as error:
        detail = str(error) if type(error) is ValueError else type(error).__name__
        raise SystemExit(f"Map sync stopped ({detail}); snapshot preserved.") from None
    print(result, json.dumps(snapshot))
