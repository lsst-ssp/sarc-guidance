# Rubin X05 SARC guidance

Source of <https://lsst-ssp.github.io/sarc-guidance/>: Rubin's implementation of the MPC's SARC process,
the guidance for community submissions of Rubin (X05) Solar System discoveries to the Minor Planet Center.

- `index.md` is the document. Edit it and push to `main`; the site rebuilds in a minute or two
  (`.github/workflows/pages.yml`, GitHub's Jekyll build).
- `_layouts/default.html` and `assets/style.css` are the page design. The title, the line above it and the
  byline are in the front matter at the top of `index.md`. The byline's date and commit id are those of the
  commit the site was built from, added by the workflow; if that commit is tagged, the tag is shown too (tag
  before pushing, or rerun the workflow from the Actions tab after tagging). Remove `status:` to drop "Draft".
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
