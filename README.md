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

## The rules

[RULES.md](RULES.md) states every rule exactly, with the identifier the report uses. The guidance states them in
prose.

## Verify a signed file

Files Rubin returns for submission carry Rubin's signature in their header, as ADES comment lines. The checker
does not verify them: [ades-sign](https://github.com/juriclab/ades-sign) does, with Rubin's key list, published with
the guidance. To check that a file is the one Rubin signed, unchanged:

```sh
curl -sO https://lsst-ssp.github.io/sarc-guidance/keys.json
ades-sign verify file.psv --keylist keys.json
```

It prints `VALID` or `INVALID` with the checker's stamp (its version, the time of the check and its settings), the
digest the signatures sign (which identifies the signed file) and the signatures found, and exits with status 1 if
a file is not valid. A signed file must travel unchanged: converting its line endings breaks the signature.
[SIGNING.md](SIGNING.md) states what a Rubin signature means.

## Questions

Open an issue in this repository, or contact Rubin's SARC contact through the form linked in the guidance.

## License

BSD 3-Clause; see [LICENSE](LICENSE).
