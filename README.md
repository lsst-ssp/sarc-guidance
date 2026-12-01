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

- ADES PSV, version 2022, as described in the guidance.
- One linkage per `trkSub`; X05 observations only.
- Every row needs `rmsRA` and `rmsDec`.
- Keep every single detection you believe belongs to the object. The MPC may not accept them at present, but we
  use them to verify the linkage. The checker leaves them out of the file it writes for the MPC (except for TNOs,
  whose single detections are submitted).

### Run

```sh
rubin-sarc-check linkages.psv --report report.csv --psv-out submit.psv --jobs 8
```

It prints each failing linkage with the rules it fails, then a summary, and exits with status 1 if any fails.

- `report.csv`: one line per linkage:

  | Column | Meaning |
  |---|---|
  | `result` | pass or fail |
  | `branch` | `asteroid` or `tno` (which rules applied) |
  | `failed` | the identifiers of the rules it failed (see [RULES.md](RULES.md)) |
  | `nights`, `tracklet_nights` | nights tested, and how many of them are tracklets |
  | `arc` | days from first to last observation tested |
  | `a`, `e`, `chi2dof`, `rms` | the fitted orbit, its χ²/dof and its residual rms (arcsec) |
  | `support` | supporting nights found (linkages with exactly three tracklets) |

- `submit.psv`: the rows to submit to the MPC, for the passing linkages only, copied unchanged.

### Options

| Option | Default | |
|---|---|---|
| `--report FILE` | | write the per-linkage report |
| `--psv-out FILE` | | write the rows to submit to the MPC |
| `--jobs N` | 1 | linkages checked in parallel (use the number of cores) |
| `--cache-dir DIR` | layup's own | where the ephemeris data is kept |
| `--missing-error ARCSEC` | none | fit rows with a blank rmsRA/rmsDec with this weight, instead of stopping |
| `--error-floor ARCSEC` | 0 | add a floor in quadrature to the fit weights |
| `--min-tracklet-sep ARCSEC` | 1.2 | the tracklet rule: first-to-last motion on the night |
| `--min-tracklet-duration MIN` | 0 | the tracklet rule: first-to-last time on the night |

Change the last two only to explore. The guidance's rules use the defaults.

## The rules

[RULES.md](RULES.md) states every rule exactly, with the identifier the report uses. The guidance states them in
prose.

## Questions

Open an issue in this repository, or contact Rubin's SARC contact through the form linked in the guidance.

## License

BSD 3-Clause; see [LICENSE](LICENSE).
