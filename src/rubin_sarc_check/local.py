"""Known objects from the MPC's catalogue, computed here (--known-objects local): nothing is sent anywhere.

1. Snapshots: the whole catalogue integrated with ASSIST to the middle of each 30-day window the data falls in,
   cached per catalogue date.
2. Candidates: from the snapshot, two-body positions at one row per linkage (as known.first_rows picks them); the
   objects within a generous radius of it.
3. Confirmation: each candidate integrated with ASSIST to the linkage's rows asked about.

Steps 1-3 run in a process pool (spawn: each worker opens its own ephemeris). Scheduling follows ssp-tools'
NearbySSO (commit 83350d9): costliest work first, in chunks of about equal cost, many more chunks than workers.
"""

import multiprocessing
import os
from argparse import Namespace
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
from tqdm import tqdm

from . import catalogue
from . import ephemeris as eph
from .rules import night, sep

WINDOW = 30  # days: one snapshot per window
MJD_J2000 = 51544.5
SCREEN, SCREEN_NEO = 300.0, 1800.0  # arcsec: two-body candidates (within 15 days of a snapshot)
MATCH = 5.0  # arcsec
BATCH = 32  # orbits integrated together (not NEOs: an encounter would shrink everyone's steps)
NEO_COST = 12  # an NEO's integration cost relative to a main-belt orbit's (ssp-tools' measurement)
CHUNKS = 16  # per worker
Q_MIN = 0.02  # au: orbits reaching closer to the Sun are not integrated (IAS15's step would go to zero; ssp-tools)
# A simulation is stopped after STEPS[0] + STEPS[1] * (years integrated) steps, and its orbits left out. Measured at
# epsilon 1e-11 on 7,800 orbits (NEOs, decades-old epochs, Earth impactors): at most 562 steps per year, and 2,276 in
# all (2008 TC3, over 16.7 years).
STEPS = (2000, 2000)


def known(psv, mjd, exposures, checked, cache_dir, jobs):
    """({trkSub: name} of the known-object linkages, the catalogue's date). exposures: {obsTime: [row]}, one row per
    linkage (known.first_rows); checked: {trkSub: [row]}, the rows it is confirmed on (its first row among them)."""
    d = psv.data
    ensure_kernels(cache_dir)
    name, el, date = catalogue.load(cache_dir)
    sky = eph.Sky(cache_dir)
    jd = mjd + 2400000.5
    t = eph.utc(jd)
    window = np.floor((t + MJD_J2000) / WINDOW) * WINDOW + WINDOW / 2 - MJD_J2000  # ASSIST time of a row's snapshot
    os.environ.setdefault("OMP_NUM_THREADS", "1")  # for the workers: one thread each
    ctx = multiprocessing.get_context("spawn")
    with ProcessPoolExecutor(jobs, mp_context=ctx, initializer=_start, initargs=(str(cache_dir),)) as pool:
        firsts = [rows[0] for rows in exposures.values()]
        snap = {w: str(p) for w, p in snapshots(pool, jobs, sky, el, np.unique(window[firsts]), date).items()}
        by_window = sorted(exposures.values(), key=lambda r: window[r[0]])  # a worker keeps one snapshot at a time
        screens = [
            (snap[window[r[0]]], t[r[0]], catalogue.excluded(el, jd[r[0]]), r, d.ra[r], d.dec[r]) for r in by_window
        ]
        found = run(pool, _screen, screens, "Known objects: candidates", "exposure")
        candidates = [(d.trkSub[i], o) for pairs in found for i, o in pairs]
        work = [(snap[window[checked[k][0]]], o, t[checked[k]]) for k, o in candidates]
        where = run(pool, _confirm, work, "Known objects: confirming", "candidate")
    result = {}
    for (k, o), (ra, dec) in zip(candidates, where, strict=True):
        rows = np.array(checked[k])
        near = sep(d.ra[rows], d.dec[rows], ra, dec) <= MATCH
        if len(set(night(mjd[rows[near]]))) >= 2:
            result.setdefault(k, str(name[o]))
    return result, date


def run(pool, func, args, label, unit):
    """[func(*a) for a in args] in the pool, in order; the progress bar counts them as they finish, in any order."""
    futures = {pool.submit(func, *a): k for k, a in enumerate(args)}
    out = [None] * len(args)
    try:
        for f in tqdm(as_completed(futures), label, len(args), unit=unit):
            out[futures[f]] = f.result()
    except BaseException:  # a failed task, a dead worker or Ctrl-C: drop the rest rather than wait for it
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    return out


def ensure_kernels(cache_dir):
    """layup's ephemeris downloads (the planets, asteroids, Earth orientation and observatory codes)."""
    files = (eph.PLANETS, eph.ASTEROIDS, eph.OBSCODES, *eph.KERNELS)
    if not all((Path(cache_dir) / f).exists() for f in files):
        from layup.utilities.bootstrap_utilties.download_utilities import download_files_if_missing
        from layup.utilities.layup_configs import AuxiliaryConfigs

        download_files_if_missing(AuxiliaryConfigs(), Namespace(ar_data_file_path=str(cache_dir)))


def snapshots(pool, jobs, sky, el, times, date):
    """{t: path} of the catalogue's barycentric states (n, 6; NaN where not integrated) at each ASSIST time t; those
    not cached are computed together, each orbit integrated once through all of them."""
    directory = sky.cache_dir / "mpc"
    directory.mkdir(parents=True, exist_ok=True)
    tag = date.replace("-", "")  # names split on "-"
    paths = {t: directory / f"snapshot-{tag}-{t + MJD_J2000:.1f}.npy" for t in times}
    todo = [t for t, p in paths.items() if not p.exists()]
    if not todo:
        return paths
    for old in directory.glob("snapshot-*.npy"):
        if old.name.split("-")[1] != tag:
            old.unlink()
    x, v, t0 = initial_states(sky, el)
    chunks = schedule(el["q"] < catalogue.NEO_Q, t0, todo, jobs)
    out = np.full((len(todo), len(el), 6), np.nan)
    args = [([(i, x[i], v[i], t0[i[0]]) for i in c], todo) for c in chunks]
    label = f"Known objects: {len(todo)} snapshot(s)"
    for parts in run(pool, _integrate, args, label, "chunk"):
        for i, s in parts:
            out[:, i] = s
    left = np.isnan(out[0, :, 0]) & ~np.isnan(x[:, 0])
    if left.any():
        print(f"Known objects: {left.sum()} orbit(s) left out at the step limit")
    for t, s in zip(todo, out, strict=True):
        part = paths[t].with_suffix(".part.npy")
        np.save(part, s)
        part.replace(paths[t])
    return paths


def initial_states(sky, el):
    """Barycentric (x, v) and ASSIST time of each orbit at its epoch; NaN for ASSIST's own perturbers and for orbits
    reaching within Q_MIN of the Sun."""
    x, v = eph.from_elements(*(el[c] for c in ("q", "e", "i", "node", "peri", "tp", "epoch")))
    epochs, which = np.unique(el["epoch"], return_inverse=True)
    t0 = eph.tt(epochs)[which]
    for group in np.split(np.argsort(which, kind="stable"), np.cumsum(np.bincount(which))[:-1]):  # orbits per epoch
        sx, sv = sky.body("sun", t0[group[0]])
        x[group] += sx
        v[group] += sv
        x[group[sky.perturbers(x[group], v[group], t0[group[0]])]] = np.nan
    v[np.isnan(x[:, 0])] = np.nan
    x[el["q"] < Q_MIN] = v[el["q"] < Q_MIN] = np.nan
    return x, v, t0


def schedule(neo, t0, times, jobs):
    """Chunks of tasks (index arrays: orbits of one epoch integrated together), costliest first, of about equal cost."""
    tasks = [np.array([i]) for i in np.flatnonzero(neo)]
    for epoch in np.unique(t0[~neo]):
        k = np.flatnonzero(~neo & (t0 == epoch))
        tasks += np.array_split(k, -(-len(k) // BATCH))
    span = np.max(np.abs(np.subtract.outer(t0, times)), axis=1) / 365.25  # years each orbit is integrated
    cost = np.array([len(i) * (0.5 + span[i[0]]) * (NEO_COST if neo[i[0]] else 1) for i in tasks])
    order = np.argsort(-cost, kind="stable")
    edges = np.searchsorted(np.cumsum(cost[order]), np.linspace(0, cost.sum(), CHUNKS * jobs + 1)[1:-1])
    return [[tasks[j] for j in c] for c in np.split(order, edges) if len(c)]


# Workers: each opens its own ephemeris (and keeps the last snapshot it read).
_sky, _snap = None, (None, None)


def _start(cache_dir):
    global _sky
    _sky = eph.Sky(cache_dir)


def _integrate(tasks, times):
    """[(indices, states (len(times), n, 6))] of tasks [(indices, x, v, t0)]. Orbits that are NaN are skipped. A
    batch stopped by the step limit is integrated again one orbit at a time, so only the orbit at fault is left out."""
    out = []
    for i, x, v, t0 in tasks:
        ok = ~np.isnan(x[:, 0])
        i, x, v = i[ok], x[ok], v[ok]
        if len(i):
            X, V, _ = eph.integrate(_sky, x, v, t0, times, max_steps(t0, times))
            if X is not None:
                out.append((i, np.concatenate([X, V], axis=2)))
            elif len(i) > 1:
                out += _integrate([(i[[k]], x[[k]], v[[k]], t0) for k in range(len(i))], times)
    return out


def max_steps(t0, times):
    return int(STEPS[0] + STEPS[1] * np.max(np.abs(np.asarray(times) - t0)) / 365.25)


def _snapshot(path):
    """The states of a snapshot and their two-body elements, kept between calls."""
    global _snap
    if _snap[0] != path:
        s = np.load(path, mmap_mode="r")
        t = float(Path(path).stem.split("-")[2]) - MJD_J2000
        sx, sv = _sky.body("sun", t)
        ok = np.flatnonzero(~np.isnan(s[:, 0]))
        _snap = (path, (s, t, ok, eph.to_elements(s[ok, :3] - sx, s[ok, 3:] - sv)))
    return _snap[1]


def _screen(path, t, excluded, rows, ra, dec):
    """[(row, object)]: objects whose two-body position at t (ASSIST time) is within SCREEN of a row (ra, dec), other
    than those excluded (a mask over the catalogue)."""
    _, t_snap, ok, (q, e, R, M0, n) = _snapshot(path)
    sx, _ = _sky.body("sun", t)
    obs = _sky.observer(t)[0] - sx
    dt = t - t_snap + M0 / n
    x, _ = eph.kepler(q, e, R, dt)
    x, _ = eph.kepler(q, e, R, dt - np.linalg.norm(x - obs, axis=1) / eph.C)  # at the light's emission
    u = (x - obs) / np.linalg.norm(x - obs, axis=1)[:, None]
    r = np.radians(ra), np.radians(dec)
    rows_u = np.stack([np.cos(r[1]) * np.cos(r[0]), np.cos(r[1]) * np.sin(r[0]), np.sin(r[1])], 1)
    radius = np.where(q < catalogue.NEO_Q, SCREEN_NEO, SCREEN)
    near = (u @ rows_u.T >= np.cos(np.radians(radius / 3600))[:, None]) & ~excluded[ok][:, None]
    return [(rows[j], int(ok[i])) for i, j in zip(*np.nonzero(near), strict=True)]


def _confirm(path, obj, times):
    """RA, Dec (degrees) of object obj, integrated from the snapshot, at ASSIST times."""
    s, t_snap, _, _ = _snapshot(path)
    X, V, _ = eph.integrate(_sky, s[[obj], :3], s[[obj], 3:], t_snap, times, max_steps(t_snap, times))
    if X is None:  # stopped at the step limit: no prediction, so no match
        return np.full(len(times), np.nan), np.full(len(times), np.nan)
    sun = np.array([_sky.body("sun", x)[0] for x in times])
    return eph.radec(eph.emitted(X[:, 0], V[:, 0], sun, _sky.observer(times)))
