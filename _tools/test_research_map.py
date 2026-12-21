"""Offline release and failure cases. No network or live snapshot writes."""

from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

import research_map as m

APP = b'''function isFormallyPublished(paper) {
  if (paper?.publication_status === "accepted") return false;
  const publicationType = String(paper?.publication_type || "").trim().toLocaleLowerCase();
  return publicationType === "conference" || publicationType === "journal"
    || publicationType === "book";
}'''
DATE = "2026-01-01T00:00:00Z"
NEXT = "2026-01-02T00:00:00Z"


def export(kind):
    return {**{k: typ() for k, typ in m.CONTEXT.items()}, "records": [], "metadata": {
        "dataset_type": kind, "public_preview_generated_at": DATE,
        "venue_type_order": ["conference", "journal", "preprint", "book"]}}


class SyncTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "stats.json"
        self.p = export(m.PAPERS)
        self.r = export(m.LINKS)
        self.add("conference", 2)
        self.add("journal", 1)
        self.add("book", 0)
        self.add("preprint", 1, "preprint")
        self.add("conference", 0, "accepted")
        self.ref = patch.object(m, "release", return_value=("a" * 40, DATE)).start()
        self.fetch = patch.object(m, "download", side_effect=self.respond).start()
        self.addCleanup(patch.stopall)

    def add(self, kind, count, status="published"):
        n = str(len(self.p["records"]))
        row = dict(paper_id="p" + n, title="Paper " + n, doi="10.1234/" + n,
                   in_scope=True, publication_type=kind, publication_status=status)
        self.p["records"].append(dict(row, map_record_count=count, has_map_location=bool(count)))
        for j in range(count):
            self.r["records"].append(dict(row, id=n + "-" + str(j), institution_id="i" + str(j),
                                          latitude=1, longitude=-2, institution_authors=["A", "B"]))

    def respond(self, url, *args):
        if url.endswith("app.js"):
            return APP
        return json.dumps(self.p if url.endswith("papers.json") else self.r).encode()

    def seed(self):
        self.assertEqual(m.sync(self.path)[0], "updated")
        self.ref.return_value = ("b" * 40, NEXT)
        self.saved = self.path.read_bytes()

    def rejected(self):
        with self.assertRaises((ValueError, KeyError, OSError, TypeError)):
            m.sync(self.path)
        self.assertEqual(self.path.read_bytes(), self.saved)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_initial_and_dry_run(self):
        result, data = m.sync(self.path, True)
        self.assertEqual(result, "would update")
        self.assertFalse(self.path.exists())
        self.seed()
        self.assertEqual(json.loads(self.saved), data)
        self.assertEqual(data, dict(schema_version=1, source_commit="a" * 40, updated_at=DATE,
                                    papers=5, published_papers=3, paper_institution_links=4))

    def test_same_counts_even_new_release(self):
        self.seed()
        for sha, stamp in [("a" * 40, DATE), ("b" * 40, NEXT)]:
            self.ref.return_value = sha, stamp
            self.assertEqual(m.sync(self.path)[0], "unchanged")
            self.assertEqual(self.path.read_bytes(), self.saved)

    def test_add_unmapped_paper_without_local_id(self):
        self.seed()
        self.add("book", 0)
        del self.p["records"][-1]["paper_id"]
        self.assertEqual(m.sync(self.path)[1]["papers"], 6)
        self.assertEqual(json.loads(self.path.read_bytes())["paper_institution_links"], 4)

    def test_publication_transition(self):
        self.seed()
        self.p["records"][-1]["publication_status"] = "published"
        self.assertEqual(m.sync(self.path)[1]["published_papers"], 4)

    def test_classification(self):
        for kind in ["book", "journal", " Conference ", "preprint"]:
            for status in ["accepted", "published"]:
                record = self.p["records"][-1]
                record.update(publication_type=kind, publication_status=status)
                self.assertEqual(m.calculate(self.p, self.r)["published_papers"],
                                 3 + int(status != "accepted" and kind != "preprint"))

    def test_distinct_locations_count_and_grouped_authors(self):
        row = self.r["records"][0]
        self.r["records"].append(dict(row, id="new", location_id="campus"))
        self.p["records"][0]["map_record_count"] += 1
        self.assertEqual(m.calculate(self.p, self.r)["paper_institution_links"], 5)

    def test_duplicate_relationship(self):
        self.seed()
        self.r["records"][1].update(institution_id="i0", institution_authors=["b", "A"])
        self.rejected()

    def test_corrupt_records(self):
        self.seed()
        for index, changes in [
            (0, {"paper_id": "p1"}), (0, {"doi": "https://doi.org/10.1234/1"}),
            (0, {"paper_id": "", "doi": ""}), (0, {"publication_type": "other"}),
            (0, {"map_record_count": True}), (0, {"has_map_location": False}),
            (1, {"id": "0-1"}), (1, {"latitude": 91}), (1, {"paper_id": "missing"}),
            (1, {"doi": "10.1234/1"}), (1, {"institution_id": ""}),
            (1, {"institution_authors": []}), (1, {"in_scope": False}),
        ]:
            with self.subTest(changes=changes):
                with patch.dict([self.p, self.r][index]["records"][0], changes):
                    self.rejected()

    def test_missing_or_partial(self):
        self.seed()
        self.r["records"].pop()
        self.rejected()
        del self.p["records"][0]["title"]
        self.rejected()

    def test_schema_and_export_mismatch(self):
        self.seed()
        with patch.dict(self.p, {"version": 2}):
            self.rejected()
        with patch.dict(self.r["metadata"], {"public_preview_generated_at": NEXT}):
            self.rejected()
        self.r["records"] = {}
        self.rejected()

    def test_malformed_or_unavailable(self):
        self.seed()
        for failure in [b'{"bad":', b'{"a":0,"a":1}', b'NaN', TimeoutError(),
                        HTTPError("https://example.org/", 404, "missing", {}, BytesIO())]:
            if isinstance(failure, HTTPError):
                self.addCleanup(failure.close)
            self.fetch.side_effect = [APP, self.respond("papers.json"), failure]
            self.rejected()

    def test_changed_publication_rule(self):
        self.seed()
        self.fetch.side_effect = [APP.replace(b"accepted", b"published")]
        self.rejected()

    def test_invalid_snapshot_counts(self):
        self.seed()
        for k, v in [("papers", -1), ("published_papers", 6), ("papers", 1.5),
                     ("paper_institution_links", True), ("paper_institution_links", 0)]:
            with self.assertRaises(ValueError):
                m.validate({**json.loads(self.saved), k: v})

    def test_mass_reduction(self):
        self.seed()
        self.p["records"].pop()
        self.rejected()

    def test_small_correction(self):
        for _ in range(10):
            self.add("journal", 0)
        self.seed()
        self.p["records"].pop()
        self.assertEqual(m.sync(self.path)[1]["papers"], 14)

    def test_stale_or_conflicting(self):
        self.seed()
        self.add("journal", 0)
        for ref in [("a" * 40, DATE), ("c" * 40, DATE)]:
            self.ref.return_value = ref
            self.rejected()

    def test_atomic_failure(self):
        self.seed()
        self.add("journal", 2)
        with patch.object(m.os, "replace", side_effect=OSError()) as replace:
            self.rejected()
            temp, target = replace.call_args.args
            self.assertEqual(Path(temp).parent, target.parent)
            self.assertNotEqual(Path(temp), target)

    def test_one_immutable_source(self):
        self.seed()
        self.ref.assert_called_once()
        self.assertEqual(len(self.fetch.call_args_list), 3)
        for call in self.fetch.call_args_list:
            self.assertIn("/" + "a" * 40 + "/web/", call.args[0])


class NetworkTests(unittest.TestCase):
    def test_latest_successful_deployment(self):
        entries = [dict(id=i, sha=str(i) * 40, ref="main", environment="github-pages") for i in [3, 2, 1]]
        success = dict(state="success", environment_url=m.SITE, created_at=DATE)
        with patch.object(m, "deployments", side_effect=[entries, [{"state": "queued"}],
                                                       [{"state": "failure"}], [success]]):
            self.assertEqual(m.release(), ("1" * 40, DATE))
        for key, value in [("environment_url", "other"), ("state", "inactive")]:
            with patch.object(m, "deployments", side_effect=[entries, [{**success, key: value}]]):
                with self.assertRaises(ValueError):
                    m.release()

    @patch.object(m.time, "sleep")
    def test_network_limits(self, sleep):
        with patch.object(m, "urlopen", side_effect=TimeoutError()) as fetch:
            with self.assertRaises(TimeoutError):
                m.download("https://example.org/")
            self.assertEqual(fetch.call_count, 3)
        for status, length in [(206, "2"), (200, "8")]:
            response = BytesIO(b"{}")
            response.status, response.headers = status, {"Content-Length": length}
            with patch.object(m, "urlopen", return_value=response):
                with self.assertRaises(ValueError):
                    m.download("https://example.org/")
