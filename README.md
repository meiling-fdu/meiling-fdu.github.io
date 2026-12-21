# Meiling Li — Academic Homepage

A lightweight, dependency-free academic homepage focused on synthetic-image forensics. The site uses HTML and CSS with optional native JavaScript for blog discovery.

## Preview locally

From the repository root, run:

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000/`.

## Starlight preview and maintenance

Run `python3 _tools/preview.py` from the repository root. Visit [the homepage](http://localhost:8037/)
or [the gold preview](http://localhost:8037/gold/). The loopback server simulates five recent
articles in memory for the second URL. To compare typography, pass an earlier stylesheet
with `--previous-css /path/to/previous.css` and visit [the comparison](http://localhost:8037/previous/).
The public homepage has no preview switch.

The profile star opens a random post. On screens at least 1110px wide, the margins use
the prototype’s Medium density formula. A gold star links to a specific article for 168 hours
from publication. Random selections are tracked in session storage. The footer pauses motion.

- `python3 -B -m unittest discover -s _tools` runs offline tests with isolated fixtures.
- With Chrome and Playwright available locally, run `node _tools/test_starlight.cjs` against
  the preview server to check session history, expiration and new-tab destinations.
  The test intercepts external requests and supplies simulated dates only in the test browser.
- `python3 -B _tools/csdn.py sync` merges the account’s rolling RSS window into
  `assets/data/csdn-posts.json`. The initial archive contains 221 IDs from Meiling_Starlight.html.
  A null publication time leaves an article in the ordinary pool. Availability means eligible
  until confirmed missing. It does not certify a successful live request.
- `python3 -B _tools/csdn.py sync --reconcile` also tries the public author listing.
  Listing access is best effort. A block or incomplete listing leaves the RSS merge intact.
  If RSS itself fails validation, the job fails before writing anything.
- `python3 -B _tools/csdn.py check` probes the archive, including disabled links. A successful
  response with article content restores eligibility. Only independent scheduled checks
  at least six days apart can disable a link. The checker saves first observations and
  the next unchecked article ID in `.github/csdn-suspects.json`. It pauses after ten consecutive
  inconclusive responses or 70 minutes, then resumes at that ID on the next run. A full pass
  resets the cursor. The job summary separates inconclusive probes from deferred links.

The two Actions entry points support manual runs on main. Sync runs every six hours,
including a deeper listing check at Sunday 00:17 UTC and on manual runs. The link check
runs Monday at 02:41 UTC. Both use the shared maintenance workflow. It commits only changed
records. When public JSON changes, the shared Pages job checks the latest build for that
revision and requests one if GitHub has not already queued, started or completed it.
This assumes Pages serves the root of main and Actions can write to main and request builds.
If a build request fails after a data commit, rerun the failed Pages job.

## Homepage analytics and visits

### Local review

Run `python3 _tools/preview.py` on loopback. The homepage and `/gold/` use an illustrative
count and start month, supplied only by the preview server. `/counter-off/` returns an empty
counter response. For the legacy comparison add `--previous-css /path/to/old.css` and
`--previous-html /path/to/old.html` and open `/previous/`. Keep those snapshots outside
the repository. The preview server does not update public files.

Run `python3 -B -m unittest discover -s _tools` to test the offline exporters. With Chrome and
Playwright installed, run `node _tools/test_visits.cjs` and `node _tools/test_starlight.cjs`
while the local preview is running. The browser tests intercept requests locally.

### Production setup after approval

1. [Register a GoatCounter site](https://www.goatcounter.com/) dedicated to
   `meiling-fdu.github.io`. Use the confirmed hosted site code from its tracking snippet.
   Limit allowed domains to the homepage hostname. Do not reuse this site for Research Map.
2. Keep the dashboard private, sharing off, and **Allow adding visitor counts on your website**
   disabled. In **Settings → Data collection → Sessions**, keep sessions enabled. Retain
   statistics from launch onward for a cumulative count. Review applicable privacy disclosures.
3. In the account menu open **API** and create a dedicated token with **Read statistics** only.
   Give no counting, export, site management or other permissions. Store it directly in
   GitHub under **Settings → Secrets and variables → Actions → Secrets** as the repository
   secret `GOATCOUNTER_API_TOKEN`. Never add it to a file, URL, chat or workflow variable.
4. Under **Actions → Variables**, set `GOATCOUNTER_SITE_CODE` to the code alone, without
   protocol, domain suffix or path. Set `GOATCOUNTER_START_DATE` to the actual UTC activation
   date in `YYYY-MM-DD` format. If launch is postponed, update it before the first export.
5. For deployment, set `data-site-code` on the visits script in `index.html`
   to that same public code. This is the tracking switch. The exporter checks that the codes
   agree. The site code is public by design. Keep the JSON empty until an actual valid response.
6. After deployment, use a consenting production browser visit and one tracked link to
   verify one non-event path `/` and the named event in the private dashboard. Verify
   `/index.html`, campaigns and fragments do not create new paths. Check that the request
   contains no query from the visited page and that the public counter endpoint stays off.
7. Manually run **Update homepage visits** on main. Confirm that the JSON contains just
   `count` and `start`, matches the private non-event homepage row over the same UTC period,
   and that Pages serves the new count. Confirm an unchanged run skips both commit and rebuild.
   Check the start month in the tooltip. Verify no tracker appears on the Research Map.
8. To stop tracking, clear the public site code and redeploy. To stop exports, disable the
   visits workflow and revoke its token. Replace the public JSON with `{}` to hide the last
   total. Removing a published snapshot cannot erase copies from earlier public Git history.

### Counting and privacy

The [official asynchronous client](https://www.goatcounter.com/help/countjs-versions) is pinned
to v5 with subresource integrity. Manual initialization prevents automatic pageviews and
automatic event binding. Only the exact HTTPS homepage origin and the two homepage paths
qualify. The script skips frames, automated browsers, DNT and Global Privacy Control. A blocked
or slow script leaves links operational. Clicks before it loads are intentionally not queued.
The client sends a fixed path, an event flag, a fixed title and at most an external referral
origin. The v5 adapter strips the URL query and screen dimensions before transmission. Recheck
this filtering and the integrity hash before updating the client.

[Session counting](https://www.goatcounter.com/help/sessions) measures visits to the path,
not distinct people over all time. GoatCounter processes IP and browser information for
session grouping and standard private aggregates. This integration creates no analytics cookie,
local visitor ID or fingerprint. Existing starlight session storage stays independent.
Privacy controls and blockers can lower the observed count.

The scheduled job runs at 00:47, 06:47, 12:47 and 18:47 UTC and shares the CSDN write lock.
It sends an authenticated [statistics request](https://www.goatcounter.com/api.json) to
`GET /api/v0/stats/hits` with `path_by_name=true`, `include_paths=/` and the explicit UTC
start. Only one matching non-event row is accepted. All other statistics remain private.
The exporter rejects ambiguous results, invalid counts, drops and unexpected start changes.
A legitimate reset or correction requires deliberate review of the prior snapshot.
The public total can lag by one sync interval plus scheduling and deployment delays.
Successive public totals are visible in Git history. Changes reuse the Pages rebuild workflow.

### Private event labels

Each activation sends at most one [event](https://www.goatcounter.com/help/events).
Publication titles use the paper label. Explicit arXiv destinations in news
and publication link rows use the arXiv label. Advisor Scholar links share one generic label.

| Area | Event labels |
| --- | --- |
| Profile and Scholar | `profile-google-scholar`, `advisor-google-scholar`, `profile-github`, `profile-linkedin`, `profile-huggingface` |
| Papers | `paper-hierasia-bench`, `paper-refprint`, `paper-resynthesis`, `paper-attribution-survey`, `paper-realworld-benchmark`, `paper-detection-survey` |
| arXiv | `arxiv-hierasia-bench`, `arxiv-refprint`, `arxiv-realworld-benchmark` |
| Datasets | `dataset-hierasia-bench`, `dataset-bc-attr-6`, `dataset-coco-attr` |
| Resources | `research-map`, `code-research-map`, `code-refprint`, `slides-refprint` |
| Blog | `blog-profile`, `blog-random-star`, `blog-gold-star` |

When changing links, update the fixed event mapping in `assets/js/visits.js` and its browser
test. No email, destination URL, blog post ID, pointer movement or hover data is sent.

## Content updates

- **Profile photo:** the published portrait is `assets/images/profile.png`. Keep its 4:5 display ratio and meaningful alternative text when replacing the image in the future.
- **CV (optional):** `assets/files/cv.pdf` may be added later for private or future use. The current homepage intentionally has no visible CV link or placeholder.
- **Publication:** duplicate one `.publication-entry` in the “Publications in AI-Generated Image Forensics” section and update its title, authors, venue, description, and links. Bold only `Meiling Li` in the author list.
- **Publication thumbnail:** add an optimized WebP image to `assets/images/publications/`, use a descriptive filename, and update the entry's `src`, dimensions, and meaningful `alt` text.
- **Project:** duplicate a `.project-entry`, then add only verified descriptions and public links.
- **News:** add a reverse-chronological `<li>` to `.news-list`, including a machine-readable `datetime`. Use only verified month/year information.

## Image optimization

Crop images intentionally before export. Prefer WebP, use the displayed aspect ratio, and keep thumbnails modest in size. Export with a trusted image editor or a WebP-capable optimizer; the site itself intentionally has no image-processing dependency.

Aim for publication thumbnails below roughly 100 KB and project images below 300 KB when visual quality allows.

## Publish with GitHub Pages

1. Create or use the intended GitHub repository under `meiling-fdu`.
2. Push `index.html`, `stylesheet.css`, and `assets/` to the default branch.
3. In **Settings → Pages**, choose **Deploy from a branch**, select the default branch and `/ (root)`, then save.
4. If the page is deployed under a repository subpath rather than `https://meiling-fdu.github.io/`, update the canonical and Open Graph URLs in `index.html`.

## Placeholder inventory

### Optional, not required for launch

- CV (`assets/files/cv.pdf`); the homepage does not link to it

### Already resolved from verified URLs

- GitHub profile (`https://github.com/meiling-fdu`)
- Email (`mailto:mlli20@fudan.edu.cn`)
- Google Scholar (`https://scholar.google.com/citations?user=rOOhvV0AAAAJ&hl=zh-CN`)
- LinkedIn (`https://www.linkedin.com/in/meiling-li-fdu/`)
- Canonical homepage (`https://meiling-fdu.github.io/`)
- Research Landscape website (`https://meiling-fdu.github.io/synthetic-image-research-map/web/?dataset=preview`)
- Research Landscape repository (`https://github.com/meiling-fdu/synthetic-image-research-map`)
- All links attached to the six publications in AI-generated image forensics

### Already available in this repository

- Research Landscape screenshot (`assets/images/projects/research-landscape.webp`)
- Six normalized publication thumbnails (`assets/images/publications/`)
- Favicon fallback (`assets/images/favicon.svg`)
- Open Graph fallback image (the Research Landscape screenshot)

Publication thumbnails use a deliberately restrained typographic treatment. Replace them only with figures that are owned by the author or clearly licensed for reuse.
