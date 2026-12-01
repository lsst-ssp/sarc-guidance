# Maintaining the guidance and the checker

## Publishing the guidance

- `index.md` is the document. Edits on `main` publish nothing.
- To publish, tag a version and push the tag:

  ```sh
  git tag v1.2.3 && git push origin v1.2.3
  ```

  The site rebuilds from the tag in a minute or two (`.github/workflows/pages.yml`, GitHub's Jekyll build). Only
  tags `vX.Y.Z` deploy: the workflow refuses any other ref, and the Pages environment accepts only tags matching
  `v*.*.*`.
- The byline shows the tag and the date of the tagged commit (not the date of the release).

## Page design

- `_layouts/default.html` and `assets/style.css` are the page design. No theme and no plugins.
- The title, the line above it (`eyebrow`) and the byline are in the front matter at the top of `index.md`. An
  optional `status:` line (e.g. `status: "Draft"`) is shown in the byline before the version.
- Files that are not pages (README, RULES, the package, ...) are listed under `exclude` in `_config.yml`.
- To preview locally: `gem install jekyll kramdown-parser-gfm && jekyll serve`.

## The checker

- `src/rubin_sarc_check/` implements [RULES.md](RULES.md). Change RULES.md first and keep the two in step; the
  prose in `index.md` should agree with both.
- Development:

  ```sh
  uv venv && uv pip install -e ".[test]" && .venv/bin/pytest
  ```

  The tests fit orbits, so they need layup's ephemeris data (downloaded on first use).
- `--missing-error ARCSEC` fits rows with a blank rmsRA/rmsDec with that weight instead of stopping (the written
  rows stay blank). It too is in `--help` but not in the README.
- `--psv-out FILE` writes the rows to submit to the MPC (passing linkages only; single detections left out except
  for TNOs; rows as read, with the error floor added to rmsRA/rmsDec and rmsCorr rescaled). It is in `--help` but deliberately not in the README, so that submitters send
  their linkages to us rather than straight to the MPC.

## History

The guidance was converted from a Claude Doc on 2026-11-30; this repository is now its source.
