# Rubin X05 SARC guidance and linkage checker

Rubin Observatory reviews community submissions of Rubin (X05) Solar System discoveries before they go to the
Minor Planet Center, as the MPC's SARC process requires. This repository holds:

- **the guidance**, published at <https://lsst-ssp.github.io/sarc-guidance/>: what we can vet, what to send and how;
- **`rubin-sarc-check`**, a program that checks your linkages against the same rules we apply, so you can see
  before you send them which ones will pass.

## Check your linkages

### Install

You need Python 3.11 or later.

```sh
pip install git+https://github.com/lsst-ssp/sarc-guidance
```

The first run downloads about 1.4 GB of planetary ephemeris data used for orbit fitting (by
[layup](https://github.com/Smithsonian/layup)); `--cache-dir` sets where it goes.

### Prepare your file

- ADES PSV, version 2022, with the header, columns and precision the guidance asks for (the checker tests all of
  it first, and stops at the first problem, saying what and where).
- No columns beyond those, except an optional `remarks`.
- One linkage per `trkSub`; X05 observations only; each row's `obsSubID` names its Rubin data product.
- Errors as published, with no floor added: we add the systematic floors ourselves.
- Every row needs `rmsRA` and `rmsDec`.
- Keep every single detection you believe belongs to the object. The MPC may not accept them at present, but we
  use them to verify the linkage.

### Run

```sh
rubin-sarc-check linkages.psv --report report.csv
```

It prints the checker's version and settings, each failing linkage with the rules it fails, then a summary, and
exits with status 1 if any fails.

`report.csv` starts with a comment line giving the checker's version, the commit it was built from and the settings
used (read it with e.g. `comment_prefix="#"` in polars, `comment="#"` in pandas), then one line per linkage:

| Column | Meaning |
|---|---|
| `result` | pass or fail |
| `branch` | `asteroid` or `tno` (which rules applied) |
| `failed` | the identifiers of the rules it failed (see [RULES.md](RULES.md)) |
| `nights`, `tracklet_nights` | nights tested, and how many of them are tracklets |
| `arc` | days from first to last observation tested |
| `a`, `e`, `chi2dof`, `rms` | the fitted orbit, its χ²/dof and its residual rms per coordinate (arcsec) |
| `support` | supporting nights found (linkages with exactly three tracklets) |

### Options

| Option | Default | |
|---|---|---|
| `--report FILE` | | write the per-linkage report |
| `--jobs N`, `-j N` | all available CPUs, at most 32 | processes run in parallel |
| `--cache-dir DIR` | layup's own | where the ephemeris data, and the MPC catalogue for `--known-objects local`, are kept |
| `--error-floor ARCSEC` | 0.01 | systematic error added in quadrature to `rmsRA`/`rmsDec` |
| `--mag-floor MAG` | 0.01 | systematic error added in quadrature to `rmsMag` |
| `--min-tracklet-sep ARCSEC` | 1.2 | the tracklet rule: first-to-last motion on the night |
| `--min-tracklet-duration MIN` | 0 | the tracklet rule: first-to-last time on the night |
| `--known-objects local` | on | check whether each linkage is a known object, from the MPC's catalogue, computed here: nothing is sent anywhere. Downloads the catalogue (~0.2 GB) once a day; the first run on data from a new month also integrates the whole catalogue to it, which takes a few minutes and is kept |
| `--known-objects jpl` | | the same check, asking JPL instead (sends the times and positions of a few rows per linkage; can take a while for a large file) |
| `--skip-known-objects` | | do not check for known objects |
| `--this-is-urgent` | off | let linkages with alert-stream rows, and known objects, pass: send these only if they are urgent, and say why |
| `--version` | | print the version and the commit it was built from |

Change the tracklet options only to explore. The guidance's rules use the defaults.

### Have it checked and signed

`--sign` sends the file to [Rubin's submission site](https://usdf-rsp-dev.slac.stanford.edu/verify-discovery/)
instead, which runs the same check, with the guidance's settings, and every detection against Rubin's database. If
every linkage passes, it signs the files to submit to the MPC:

```sh
rubin-sarc-check linkages.psv --sign
```

It prints the site's progress and how the check ended, and writes `linkages.signed.psv` and, if some linkages are
TNOs, `linkages.signed.tno.psv` (`--psv-out FILE` names them FILE and FILE with `.tno` before the extension);
`--report FILE` writes the site's report. It then prints how to send the signed files to the MPC (the site's
current steps) and writes `linkages.ticket.txt`, the text of the MPC ticket, ready to paste. It takes none of the
options that change the check.

It needs a GitHub login, which the site uses only to learn your username: `$GITHUB_TOKEN`, `$GH_TOKEN` or the
[GitHub CLI](https://cli.github.com)'s (`gh auth login`), in that order. Without the CLI, create a token at
<https://github.com/settings/personal-access-tokens/new> with no permissions, and `export GITHUB_TOKEN=<the token>`.

| Exit status | |
|---|---|
| 0 | signed |
| 1 | some linkages fail: nothing is signed; it prints them, with the file's page on the site, where you can ask for a review |
| 2 | the file could not be checked (it says why) |
| 3 | no GitHub login, or GitHub did not accept the token |
| 4 | try again later: a limit was reached, or the site is unavailable |

`--service URL` (or `$SARC_SERVICE`) sends it to another copy of the site.

## The rules

[RULES.md](RULES.md) states every rule exactly, with the identifier the report uses. The guidance states them in
prose.

## Questions

Open an issue in this repository, or contact Rubin's SARC contact through the form linked in the guidance.

## License

BSD 3-Clause; see [LICENSE](LICENSE).
