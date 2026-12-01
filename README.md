# Rubin X05 SARC guidance

Source of <https://lsst-ssp.github.io/sarc-guidance/>: Rubin's implementation of the MPC's SARC process,
the guidance for community submissions of Rubin (X05) Solar System discoveries to the Minor Planet Center.

- `index.md` is the document. Edit it on `main`; pushing to `main` publishes nothing. To publish, tag a version
  and push the tag: `git tag v1.2.3 && git push origin v1.2.3`. The site rebuilds from the tag in a minute or two
  (`.github/workflows/pages.yml`, GitHub's Jekyll build). Only tags `vX.Y.Z` deploy; the Pages environment allows
  no other ref.
- `_layouts/default.html` and `assets/style.css` are the page design. The title, the line above it and the
  byline are in the front matter at the top of `index.md`. The workflow adds the version (the tag) and the date of
  the tagged commit to the byline. An optional `status:` line (e.g. `status: "Draft"`) is shown before them.
- No theme and no plugins. To preview locally: `gem install jekyll kramdown-parser-gfm && jekyll serve`.

The document was converted from a Claude Doc on 2026-11-30; this repository is now its source.

## The checker: `rubin-sarc-check`

A Python package (`src/rubin_sarc_check`) that checks the linkages in an ADES PSV file against the rules in
[RULES.md](RULES.md), fitting orbits with [layup](https://github.com/Smithsonian/layup) (which uses ASSIST).

```sh
pip install git+https://github.com/lsst-ssp/sarc-guidance
rubin-sarc-check linkages.psv --report report.csv --psv-out submit.psv --jobs 8
```

- Prints each failing linkage with the rules it fails, and a summary; exits 1 if any linkage fails.
- `--report` writes one CSV line per linkage: the result, TNO or not, the failed rules, and the numbers behind them.
- `--psv-out` writes the rows to submit to the MPC: the passing linkages, without the single nights that only
  support a three-tracklet linkage. Rows are copied verbatim.
- Every row needs `rmsRA` and `rmsDec`; `--missing-error ARCSEC` fits blank ones with that weight instead of
  stopping. `--error-floor ARCSEC` adds a floor to the fit weights (default none).
- layup downloads about 1.4 GB of ephemeris data on first use; `--cache-dir` puts it elsewhere.

Development: `uv venv && uv pip install -e ".[test]" && .venv/bin/pytest` (the tests fit orbits, so they need the
layup data too).
