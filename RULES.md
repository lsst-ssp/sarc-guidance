# Linkage rules checked by `rubin-sarc-check`

These are the rules a linkage of Rubin (X05) detections must meet for Rubin to vet it for the MPC. They are our
reading of the MPC's [ITF-to-ITF criteria](https://docs.minorplanetcenter.net/mpc-ops-docs/identifications/acceptance-criteria/)
plus Rubin's additions. The published guidance (`index.md`) states the rules in prose; this file is the exact
statement, and `src/rubin_sarc_check/` implements it. Each rule has an identifier, used in the checker's report.

## Input

- An ADES PSV file (version 2022). Every row is an X05 observation; a linkage is the set of rows sharing a `trkSub`.
- `rmsRA` and `rmsDec` are required on every row (arcsec; `rmsRA` is the error in RA·cos Dec). A blank value is an
  error unless `--missing-error ARCSEC` is given, which uses that value as the row's weight in the orbit fit.
- Errors are sent as published. An error floor (`--error-floor ARCSEC`, default 0.01″) is added in quadrature to
  `rmsRA` and `rmsDec`, both for the fit weights and in the rows written for submission, where `rmsCorr` is rescaled
  so the RA–Dec covariance is unchanged (when both are present); `--mag-floor MAG` (default 0.01 mag) is added in
  quadrature to `rmsMag` in the rows written. A blank value stays blank; nothing else in a row is changed.

## File format

Checked before anything else (`src/rubin_sarc_check/fileformat.py`); the first problem stops the run (exit status 2).

**Header**

| Block | Required |
|---|---|
| first line | `# version=2022` |
| `# observatory` | `! mpcCode X05` and `! name Vera C. Rubin Observatory` |
| `# submitter` | `! name` and `! institution`; the name must not be `V. Rubin LSST`, Rubin's own program code (`--rubin-submitter` allows it, for Rubin's own batches) |
| `# observers` | `! name Vera C. Rubin Observatory` |
| `# measurers` | at least one `! name` |
| `# telescope` | `! design Modified Paul-Baker`, `! aperture 8.4`, `! detector CCD`, `! name Simonyi Survey Telescope - LSSTCam` |
| `# software` | `! astrometry LSST Science Pipelines`, `! photometry LSST Science Pipelines`, and `! objectDetection` |
| `# fundingSource` | present, with a value |
| `# comment` | at least one `! line` |
| every `!` line | a value of at most 100 characters (the ADES limit) |

**Columns and values**

- Required columns: trkSub, mode, stn, obsTime, ra, dec, rmsRA, rmsDec, astCat, mag, rmsMag, band, photCat, obsSubID;
  `rmsCorr` is optional. Only rmsCorr, mag, rmsMag (and rmsRA/rmsDec, see Input) may be blank.
- mode `CCD`, stn `X05`, astCat `Gaia3`, photCat `LSST2502`, band one of `Lu Lg Lr Li Lz Ly`; trkSub 1 to 8
  characters.
- Exact precision: obsTime `YYYY-MM-DDTHH:MM:SS.sssZ`; ra, dec 8 decimals; rmsRA, rmsDec, rmsCorr 4; mag 3;
  rmsMag 4.
- ra in [0, 360), dec in [−90, 90]; obsTime from 2024-10-01 (before DP1's first observations) to now; rmsRA,
  rmsDec, rmsMag positive.
- obsSubID `LSST-<product>-<digits>` with product DP1-DS, DP1-S, DP2-DS, DP2-S, AP-DS or AP-S (`--any-obssubid`
  accepts any `LSST-<A>-<B>-<digits>` or `X05-...`); no obsSubID twice.
- The median rmsRA and rmsDec must lie in 0.001–10″ and the median rmsMag in 0.0001–2 mag; outside, the column is
  in the wrong unit. Rows with rmsRA or rmsDec above 0.4″, or rmsMag above 1 mag, are reported as warnings.

## Nights and tracklets

- A row's **night** is `floor(MJD_UTC - 0.5)`: nights run from noon to noon UTC.
- A **tracklet night** is a night with two or more detections whose first and last detections (in time) are at
  least **1.2″** apart on the sky (`--min-tracklet-sep`) and at least a given time apart (`--min-tracklet-duration`,
  minutes; default 0, no limit).
- Every other night is a **single night**: one detection, or several detections closer than those limits.

## Which rules apply: TNO or not

An orbit is fitted to all of the linkage's rows. The linkage is a **TNO** if that fit converges and the orbit is
either bound with a ≥ 30 au, or unbound with the object at least 30 au from the Sun at the fit epoch. Otherwise
(including when the fit does not converge) it is not a TNO.

## Rows tested and submitted

- **Not a TNO:** the rows of tracklet nights only. Single nights are not submitted; they can only support a
  three-tracklet linkage (rule `support`).
- **TNO:** all rows.

The rows to submit are written in two files (`--psv-out`): the non-TNO linkages, and the TNOs separately (`.tno`
before the extension), for the MPC's TNO queue. Each keeps the input's header and carries the checker's stamp, followed
by a line of its own saying which part the file holds.

All the rules below are evaluated on these rows, with the orbit fitted to them (for a TNO, the fit to all rows).

## Rules

Night counts, arcs and apparitions are of the rows tested. The arc is the time from the first to the last row, in
days. An **apparition** is a run of nights with no gap longer than 237 nights between consecutive nights.

| Rule | Applies to | Passes when |
|---|---|---|
| `nights` | all | at least 3 nights |
| `arc` | all | arc ≥ 3 days |
| `three-night-arc` | all | not (exactly 3 nights and arc > 15 days) |
| `ends` | all | not (the first and the last night both have a single row) |
| `second-apparition` | all | not (exactly 2 apparitions and the later one has a single night) |
| `apparitions` | all | 1 apparition; or 2, with the larger ≥ 3 nights and the smaller ≥ 2; or 3–4, with the largest ≥ 3 nights; or 5+, with the largest ≥ 3 nights or the second largest ≥ 2 |
| `fit` | all | the orbit fit converges |
| `chi2` | all | χ²/dof ≤ 2 (dof at least 1) |
| `orbit-quality` | all | not (exactly 3 nights, arc < 15 days, rms > 0.25″ **and** the orbit insufficient), where rms is the per-coordinate residual rms, √(mean of (ΔRA·cos Dec² + ΔDec²)/2) over the rows, and the orbit is sufficient when σ(a) < 0.05 au, σ(q) < 0.05 au, σ(e) < 0.05, σ(i) < 0.5° and e < 0.5 (1-σ, from the fit covariance). The MPC rejects only when all hold together. It defines orbit quality only for 3 nights, so with more nights the orbit counts as sufficient and only `fit` can reject. |
| `support` | not a TNO, exactly 3 tracklet nights | at least 2 single nights, each no more than 10 nights before the first or after the last tracklet night, have a detection within **0.6″** of the position predicted by the fit to the tracklet nights. Distance only: neither the prediction's uncertainty nor the detection's error is used. |
| `duplicate-time` | all | no two of the linkage's rows (single nights included) in the same second (almost always a deblender parent and its child) |
| `tno-window` | TNO | some span whose first and last nights are fewer than 30 nights apart holds at least 8 rows on at least 6 nights |

A linkage passes if every rule that applies passes.
