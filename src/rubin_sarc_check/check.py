"""Check every linkage of a PSV file against RULES.md, one linkage per task, in parallel."""

import dataclasses
import multiprocessing
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field

import numpy as np
from tqdm import tqdm

from . import rules
from .orbits import FIT_COLUMNS, Layup
from .psv import mjd_utc


@dataclass
class Options:
    min_tracklet_sep: float = 1.2  # arcsec
    min_tracklet_duration: float = 0.0  # minutes
    error_floor: float = 0.01  # arcsec, added in quadrature to rmsRA/rmsDec (fit weights and the rows written)
    mag_floor: float = 0.01  # mag, added in quadrature to rmsMag in the rows written
    missing_error: float | None = None  # arcsec, the fit weight of a blank rmsRA/rmsDec; None: a blank is an error


@dataclass
class Result:
    trkSub: str
    tno: bool
    rules: dict[str, bool]
    rows: np.ndarray  # the rows to submit (indices into the file)
    info: dict = field(default_factory=dict)

    @property
    def passed(self):
        return all(self.rules.values())


def fit_weights(d, opt):
    """rmsRA/rmsDec as fit weights: blanks replaced by opt.missing_error (or an error), the floor added."""
    w = {}
    for c in ("rmsRA", "rmsDec"):
        blank = np.isnan(d[c])
        if blank.any() and opt.missing_error is None:
            raise ValueError(
                f"{blank.sum()} row(s) have a blank {c} (first: data row {np.flatnonzero(blank)[0] + 1}); "
                "use --missing-error to fit with a weight for them"
            )
        w[c] = np.hypot(np.where(blank, opt.missing_error or 0.0, d[c]), opt.error_floor)
    return w


def check(psv, opt, cache_dir, jobs=1):
    d = psv.data
    if not (d.stn == "X05").all():
        raise ValueError("only X05 observations are supported")
    w = fit_weights(d, opt)
    rows = np.rec.fromarrays([w.get(c, d[c]) for c in FIT_COLUMNS], names=FIT_COLUMNS)
    mjd = mjd_utc(d.obsTime)
    index = [np.flatnonzero(d.trkSub == t) for t in dict.fromkeys(d.trkSub)]
    tasks = [(rows[i], mjd[i], i, opt.min_tracklet_sep, opt.min_tracklet_duration) for i in index]
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(jobs, mp_context=ctx, initializer=_start, initargs=(cache_dir,)) as pool:
        results = pool.map(_evaluate, *zip(*tasks, strict=True))
        return list(tqdm(results, "Linkages", len(tasks), unit="linkage"))


_layup = None  # each worker's own layup


def _start(cache_dir):
    global _layup
    _layup = Layup(cache_dir)


def _evaluate(rows, mjd, index, min_sep, min_duration):
    """One linkage: rows (FIT_COLUMNS, fit weights), their MJDs (UTC), their indices into the file. A TNO is judged
    by the TNO rules and, if it fails them, by the tracklet rules, which it may pass instead; it stays a TNO."""
    trk = rules.on_tracklet_night(mjd, rows.ra, rows.dec, min_sep, min_duration)
    first = _layup.fit(rows)  # all rows: decides TNO or not
    tno = rules.is_tno(first)
    res = _judge(rows, mjd, index, trk, first, tno)
    if tno and not res.passed:
        alt = _judge(rows, mjd, index, trk, first, tno=False)
        if alt.passed:
            return dataclasses.replace(alt, tno=True)
    return res


def _judge(rows, mjd, index, trk, first, tno):
    """The linkage by the TNO rules (tno) or the tracklet rules; first is the fit to all its rows."""
    sent = np.ones(len(rows), bool) if tno else trk
    res = Result(rows.trkSub[0], tno, {}, index[sent], {"tracklet_nights": len(np.unique(rules.night(mjd[trk])))})
    if sent.sum() == 0:
        res.rules["nights"] = False
        return res
    # The tracklet-night fit starts from the all-row orbit: layup's own starting-orbit search can fail on a subset
    # that fits well (e9e79645 in v13).
    orbit = first if tno else _layup.fit(rows[trk], first) if trk.sum() >= 3 else None
    rms = np.nan
    if orbit is not None:
        rms = float(np.sqrt(np.mean(_layup.offsets(orbit, rows[sent]) ** 2) / 2))  # per coordinate
        res.info |= {"a": orbit.a, "e": orbit.e, "chi2dof": orbit.chi2dof, "rms": rms}
    res.rules |= rules.counts(mjd[sent]) | rules.fit(mjd[sent], orbit, rms)
    res.rules["duplicate-time"] = rules.duplicate_time(mjd)  # all of the linkage's rows
    res.info |= {"nights": len(np.unique(rules.night(mjd[sent]))), "arc": float(np.ptp(mjd[sent]))}
    if tno:
        res.rules["tno-window"] = rules.tno_window(mjd[sent])
    elif res.info["tracklet_nights"] == 3:
        res.info["support"] = n = _support(rows, mjd, trk, orbit)
        res.rules["support"] = n >= 2
    return res


def _support(rows, mjd, trk, orbit):
    """How many single nights near the tracklet nights have a detection within 0.6" of the prediction."""
    nights, n = rules.night(mjd[trk]), rules.night(mjd)
    cand = ~trk & (n >= nights.min() - rules.SUPPORT_PAD) & (n <= nights.max() + rules.SUPPORT_PAD)
    if orbit is None or not cand.any():
        return 0
    near = _layup.offsets(orbit, rows[cand]) <= rules.SUPPORT_SEP
    return len(np.unique(n[cand][near]))
