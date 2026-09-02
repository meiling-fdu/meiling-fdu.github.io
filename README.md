# Meiling Li — Academic Homepage

A lightweight, dependency-free academic homepage focused on synthetic-image forensics. It is plain HTML and CSS and is ready for GitHub Pages.

## Preview locally

From the repository root, run:

```bash
python3 -m http.server 8000
```

Then open `http://localhost:8000/`.

## Content updates

- **Profile photo:** the published portrait is `assets/images/profile.png`. Keep its 4:5 display ratio and meaningful alternative text when replacing the image in the future.
- **CV (optional):** `assets/files/cv.pdf` may be added later for private or future use. The current homepage intentionally has no visible CV link or placeholder.
- **Publication:** duplicate one `.publication-entry` in the Selected Publications section and update its title, authors, venue, description, and links. Bold only `Meiling Li` in the author list.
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
- All links attached to the five selected publications

### Already available in this repository

- Research Landscape screenshot (`assets/images/projects/research-landscape.webp`)
- Five normalized publication thumbnails (`assets/images/publications/`)
- Favicon fallback (`assets/images/favicon.svg`)
- Open Graph fallback image (the Research Landscape screenshot)

Publication thumbnails use a deliberately restrained typographic treatment. Replace them only with figures that are owned by the author or clearly licensed for reuse.
