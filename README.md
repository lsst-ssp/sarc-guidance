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
