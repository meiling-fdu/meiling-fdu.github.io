# Public Research Map statistics

Run these commands from the homepage root with Python 3.11 or later.

```sh
python3 -B -m unittest discover -s _tools -p test_research_map.py
python3 -B _tools/research_map.py --dry-run
python3 -B _tools/research_map.py
```

The test suite is offline. Dry runs read the public upstream and report the verified candidate without writing files. The last command can replace only the local public snapshot. The CLI queries GitHub Pages deployment metadata via GitHub CLI when available, with a public REST fallback. It reads app.js as text and both public preview exports from the same immutable commit of [the Research Map](https://github.com/meiling-fdu/synthetic-image-research-map). It never runs upstream code. The optimized browser dataset is built from these exports.

- **Papers** counts distinct public paper records, including papers without a mapped institution. Stable aliases include paper ID, DOI, OpenAlex URL and arXiv ID. Conflicting or duplicate identifiers fail the run.
- **Published Papers** follows the public app's isFormallyPublished rule. Conference, journal and book papers qualify unless their status is accepted. Preprints are excluded. A change to the checked function requires review.
- **Paper–Institution Links** counts public map records, called Institution Records in the app. Each record can group multiple authors. Separate locations or author sets can distinguish links for the same paper and institution. The script checks record identities, coordinates, author sets and every paper’s declared link count.

The main-branch workflow runs at 00:32, 06:32, 12:32 and 18:32 UTC and supports manual dispatch. Expect up to six hours plus queue, build and cache time after a successful map deployment. Delayed or skipped runs can extend this interval. It shares the homepage maintenance lock, checks out current main and uses the built-in token. A regular push rejects conflicting updates. Only a changed snapshot requests a Pages rebuild.

An unchanged triple preserves the file byte for byte. The SHA and UTC deployment time identify the release that last changed the counts. Snapshot writes use a temporary file in the same directory followed by atomic replacement. A timeout, invalid schema, incomplete release, stale change, empty metric or drop of more than 10% in any count stops the update. A later run can recover automatically from a transient failure. For a persistent error, inspect the public release and its validation results, compare the public app's definitions, and review any legitimate large corrections or schema changes before updating the guard or snapshot. The preview WebP is a static illustration and is refreshed separately.

## Recovery

A pending job may be replaced in the shared concurrency group. Every run reads the latest successful deployment, so the next successful run catches up even after skipped runs. Check Pages separately if a push succeeded but the rebuild failed. Retry the existing Pages build for the current main revision if needed.

For a verified correction exceeding the reduction guard, confirm the deployed SHA, public validation results, and per-paper link totals independently. In an isolated checkout, call sync with a fresh temporary output path. Review the six fields and diff against main, then submit only the verified snapshot for review. Keep the guard enabled and confirm a normal dry run reports unchanged.
