"""Known objects (RULES.md, "Known objects"): which linkages a known object matches, asked of an outside service
(--known-objects). Sends the times and positions of a few rows of each linkage, nothing else."""

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .rules import night, sep

JPL = "https://ssd-api.jpl.nasa.gov/sb_ident.api"  # JPL's Small-Body Identification API, version 1.1
MATCH = 5.0  # arcsec: an object matches a row if predicted this close to it
NEEDED = 2  # of the (up to) three rows asked about, how many one object must match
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
    for attempt in range(TRIES):  # 500 and 503: the database is unavailable or overloaded; try again later
        try:
            with urllib.request.urlopen(f"{JPL}?{urllib.parse.urlencode(query)}", timeout=600) as r:
                answer = json.load(r)
            break
        except urllib.error.HTTPError as e:
            if e.code not in (500, 503):
                raise ValueError(f"--known-objects: JPL refused {query}: {e.read().decode()}") from e
        except OSError:
            pass
        time.sleep(30 * 2**attempt)
    else:
        raise ValueError(f"--known-objects: JPL did not answer for JD {jd} in {TRIES} tries")
    if answer["signature"]["version"] != "1.1":
        raise ValueError(f"--known-objects: JPL's API is version {answer['signature']['version']}, not 1.1")
    return [(x[0].strip("()"), *degrees(x[1], x[2])) for x in answer.get("data_second_pass", [])]


SERVICES = {"jpl": jpl}


def sampled(d, mjd):
    """Per linkage, a row from its first, middle and last night (by night), each from the exposure that the most
    linkages have rows in, so that fewer exposures are asked about."""
    shared = Counter(t for t, _ in set(zip(d.obsTime, d.trkSub, strict=True)))
    n, rows = night(mjd), []
    for t in dict.fromkeys(d.trkSub):
        idx = np.flatnonzero(d.trkSub == t)
        nights = sorted(set(n[idx]))
        for k in sorted({nights[0], nights[len(nights) // 2], nights[-1]}):
            rows.append(max(idx[n[idx] == k], key=lambda i: shared[d.obsTime[i]]))
    return rows


def known(psv, mjd, service):
    """{trkSub: designation} of the linkages a known object matches. One request per exposure asked about."""
    d, ask = psv.data, SERVICES[service]
    exposures = defaultdict(list)
    for i in sampled(d, mjd):
        exposures[d.obsTime[i]].append(i)
    jd = {t: mjd[v[0]] + 2400000.5 for t, v in exposures.items()}
    with ThreadPoolExecutor(PARALLEL) as pool:
        answers = pool.map(lambda t: ask(jd[t], d.ra[exposures[t]], d.dec[exposures[t]]), exposures)
    votes = Counter()  # (trkSub, designation): rows matched
    for rows, objects in zip(exposures.values(), answers, strict=True):
        for i in rows:
            for name in {n for n, ra, dec in objects if sep(d.ra[i], d.dec[i], ra, dec) <= MATCH}:
                votes[d.trkSub[i], name] += 1
    return {t: name for (t, name), n in votes.items() if n >= NEEDED}
