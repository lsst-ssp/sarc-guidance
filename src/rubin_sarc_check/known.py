"""Known objects (RULES.md, "Known objects"): which linkages a known object matches (--known-objects). Computed here
from the MPC's catalogue (local.py), or asked of an outside service, which is sent the times and positions of a few
rows of each linkage, nothing else."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
from tqdm import tqdm

from . import local
from .rules import night, sep

JPL = "https://ssd-api.jpl.nasa.gov/sb_ident.api"  # JPL's Small-Body Identification API, version 1.1
HORIZONS = "https://ssd.jpl.nasa.gov/api/horizons.api"  # JPL Horizons, version 1.2
MATCH = 5.0  # arcsec: an object matches a row if predicted this close to it
MARGIN = 0.01  # degrees added around the rows of an exposure
PARALLEL, TRIES = 4, 4


def sexagesimal(x, hours):
    """hh-mm-ss.sss (hours) or [M]dd-mm-ss.ss (degrees), as JPL takes them."""
    s = round(abs(x) / 15 * 3600 if hours else abs(x) * 3600, 3 if hours else 2)
    sign = "M" if x < 0 else ""
    return f"{sign}{int(s // 3600):02d}-{int(s % 3600 // 60):02d}-{s % 60:0{6 if hours else 5}.{3 if hours else 2}f}"


def degrees(ra, dec):
    """JPL's "hh:mm:ss.ss" and "dd mm'ss.s\"" in degrees."""
    h, m, s = (float(x) for x in ra.split(":"))
    d, rest = dec.split(" ", 1)
    dm, ds = rest.rstrip('"').split("'")
    sign = -1 if d.startswith("-") else 1
    return 15 * (h + m / 60 + s / 3600), sign * (abs(float(d)) + float(dm) / 60 + float(ds) / 3600)


def jpl(jd, ra, dec):
    """[(designation, ra, dec)] of the known objects JPL predicts, seen from X05 at jd (UTC), in the box around the
    positions ra, dec (degrees; the rows of one exposure)."""
    cos = np.cos(np.radians(np.mean(dec)))
    ra_c = np.degrees(np.arctan2(np.mean(np.sin(np.radians(ra))), np.mean(np.cos(np.radians(ra))))) % 360
    dra = (np.asarray(ra) - ra_c + 180) % 360 - 180
    query = {
        "mpc-code": "X05",
        "obs-time": f"{jd:.8f}",
        "fov-ra-center": sexagesimal(ra_c, hours=True),
        "fov-dec-center": sexagesimal((np.max(dec) + np.min(dec)) / 2, hours=False),
        "fov-ra-hwidth": f"{np.max(np.abs(dra)) + MARGIN / cos:.5f}",  # degrees of RA: never smaller than needed
        "fov-dec-hwidth": f"{(np.max(dec) - np.min(dec)) / 2 + MARGIN:.5f}",
        "two-pass": "true",
        "suppress-first-pass": "true",
    }
    answer = get(JPL, query, "1.1")
    return [(x[0], *degrees(x[1], x[2])) for x in answer.get("data_second_pass", [])]


def horizons(name, jds):
    """[(ra, dec)] of the object JPL's identification API calls name, seen from X05 at each of jds (UTC)."""
    query = {
        "format": "json",
        "COMMAND": f"'{command(name)}'",
        "CENTER": "'X05@399'",
        "MAKE_EPHEM": "YES",
        "EPHEM_TYPE": "OBSERVER",
        "TLIST": " ".join(f"'{jd:.8f}'" for jd in jds),
        "TLIST_TYPE": "JD",
        "TIME_TYPE": "UT",
        "QUANTITIES": "'1'",
        "ANG_FORMAT": "DEG",
        "EXTRA_PREC": "YES",
        "CSV_FORMAT": "YES",
    }
    text = get(HORIZONS, query, "1.2")["result"]
    if "$$SOE" not in text:
        raise ValueError(f"--known-objects: Horizons has no ephemeris for {name}: {text[-500:]}")
    lines = text[text.index("$$SOE") + 5 : text.index("$$EOE")].strip().splitlines()
    return [(float(x.split(",")[3]), float(x.split(",")[4])) for x in lines]


def command(name):
    """The Horizons COMMAND for an object as the identification API names it: "(2012 LL5)" -> "DES=2012 LL5;",
    "433 Eros (A898 PA)" -> "433;"; a comet, "C/2019 L3 (ATLAS)" or "29P/Schwassmann-Wachmann 1", by its designation
    (its latest apparition, no fragments)."""
    if name.startswith("("):  # unnumbered: its provisional designation
        return f"DES={name.strip('()')};"
    first = name.split(" (")[0]
    if "/" in first:
        prefix, rest = first.split("/", 1)
        designation = prefix if prefix[0].isdigit() else f"{prefix}/{' '.join(rest.split()[:2])}"
        return f"DES={designation}; CAP; NOFRAG;"
    return f"{first.split()[0]};"  # numbered


def get(url, query, version):
    """The JSON answer of one of JPL's APIs (of the given version), retried while it is unavailable or overloaded."""
    for attempt in range(TRIES):
        try:
            with urllib.request.urlopen(f"{url}?{urllib.parse.urlencode(query)}", timeout=600) as r:
                answer = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (500, 503):
                raise ValueError(f"--known-objects: {url} refused {query}: {e.read().decode()[:500]}") from e
        except OSError:
            pass
        time.sleep(30 * 2**attempt)
    else:
        raise ValueError(f"--known-objects: {url} did not answer {query} in {TRIES} tries")
    if answer["signature"]["version"] != version:
        raise ValueError(f"--known-objects: {url} is version {answer['signature']['version']}, not {version}")
    return answer


SERVICES = {"jpl": (jpl, horizons)}
CHOICES = ("local", *SERVICES)


def first_rows(d):
    """One row per linkage, from as few exposures as possible: exposures taken greedily, each the one with rows of the
    most linkages not yet covered."""
    by_exposure = defaultdict(dict)  # exposure: {trkSub: a row}
    for i, (t, k) in enumerate(zip(d.obsTime, d.trkSub, strict=True)):
        by_exposure[t].setdefault(k, i)
    rows, left = {}, set(d.trkSub)
    while left:
        t = max(by_exposure, key=lambda e: len(left & by_exposure[e].keys()))
        for k in left & by_exposure[t].keys():
            rows[k] = by_exposure[t][k]
        left -= by_exposure[t].keys()
    return rows


def checked_rows(d, mjd, trk, first):
    """The first row of each of the linkage's first, middle and last nights, other than the night of row first."""
    idx = np.flatnonzero(d.trkSub == trk)
    n = night(mjd[idx])
    nights = sorted(set(n))
    picked = {nights[0], nights[len(nights) // 2], nights[-1]} - {night(mjd[first])}
    return [idx[n == k][0] for k in sorted(picked)]


def known(psv, mjd, service, cache_dir, jobs):
    """({trkSub: designation} of the known-object linkages, the MPC catalogue's date or None): candidates from one
    row per linkage (grouped by exposure), then each candidate's predicted positions at the linkage's checked rows."""
    d = psv.data
    first, exposures = first_rows(d), defaultdict(list)
    for i in first.values():
        exposures[d.obsTime[i]].append(i)
    if service == "local":
        checked = {k: [i, *checked_rows(d, mjd, k, i)] for k, i in first.items()}
        return local.known(psv, mjd, exposures, checked, cache_dir, jobs)
    return ask(psv, mjd, service, first, exposures), None


def ask(psv, mjd, service, first, exposures):
    """known() from an outside service: one request per exposure, then one per candidate."""
    d, (identify, ephemeris) = psv.data, SERVICES[service]
    jd = mjd + 2400000.5
    with ThreadPoolExecutor(PARALLEL) as pool:
        answers = pool.map(lambda t: identify(jd[exposures[t][0]], d.ra[exposures[t]], d.dec[exposures[t]]), exposures)
        answers = list(tqdm(answers, "Known objects: candidates", len(exposures), unit="exposure"))
        candidates = [
            (d.trkSub[i], name)
            for rows, objects in zip(exposures.values(), answers, strict=True)
            for i in rows
            for name in dict.fromkeys(n for n, ra, dec in objects if sep(d.ra[i], d.dec[i], ra, dec) <= MATCH)
        ]
        rows = {k: checked_rows(d, mjd, k, first[k]) for k, _ in candidates}
        where = pool.map(lambda c: ephemeris(c[1], jd[rows[c[0]]]), candidates)
        where = list(tqdm(where, "Known objects: confirming", len(candidates), unit="candidate"))
        found = {}
        for (k, name), positions in zip(candidates, where, strict=True):
            near = sep(d.ra[rows[k]], d.dec[rows[k]], *np.array(positions).T) <= MATCH
            if near.any():
                found.setdefault(k, name.strip("()"))
    return found
