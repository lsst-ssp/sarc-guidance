"""The MPC's orbit catalogue (MPCORB, as JSON, and the comets' elements), downloaded daily and kept as arrays."""

import datetime
import gzip
import json
import time
import urllib.request
from pathlib import Path

import numpy as np

MPCORB = "https://minorplanetcenter.net/Extended_Files/mpcorb_extended.json.gz"
COMETS = "https://minorplanetcenter.net/iau/MPCORB/CometEls.txt"
MAX_AGE = 86400  # seconds: downloaded again when older
NEO_Q = 1.3  # au: perihelion of a near-Earth object
COLUMNS = ("q", "e", "i", "node", "peri", "tp", "epoch", "arc", "last")  # au, -, degrees, TT JD; arc days, last JD


def load(cache_dir):
    """(name, elements, date): object names, a structured array of COLUMNS (arc, last NaN when not given) and the
    catalogue's date (YYYYMMDD, of the MPCORB download)."""
    directory = Path(cache_dir) / "mpc"
    directory.mkdir(parents=True, exist_ok=True)
    fresh = [download(url, directory / Path(url).name) for url in (MPCORB, COMETS)]
    npz = directory / "catalogue.npz"
    if any(fresh) or not npz.exists():
        name, el = parse(directory / Path(MPCORB).name, directory / Path(COMETS).name)
        np.savez(npz, name=name, el=el)
    date = datetime.date.fromtimestamp((directory / Path(MPCORB).name).stat().st_mtime).strftime("%Y%m%d")
    with np.load(npz, allow_pickle=False) as f:
        return f["name"], f["el"], date


def download(url, path):
    """Download url to path if it is missing or older than MAX_AGE; True if it did."""
    if path.exists() and time.time() - path.stat().st_mtime < MAX_AGE:
        return False
    part = path.with_suffix(".part")
    with urllib.request.urlopen(url, timeout=600) as r, open(part, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
    part.replace(path)
    return True


def parse(mpcorb, comets):
    with gzip.open(mpcorb) as f:
        rows = [asteroid(o) for o in json.load(f)]
    rows += [comet(line) for line in comets.read_text().splitlines() if line.strip()]
    rows = [r for r in rows if r is not None]
    el = np.array([r[1:] for r in rows], dtype=[(c, "f8") for c in COLUMNS])
    return np.array([r[0] for r in rows]), el


def asteroid(o):
    """(name, *COLUMNS) of an MPCORB JSON object: its number and name, or its designation."""
    name = f"{o['Number'].strip('()')} {o.get('Name', '')}".strip() if "Number" in o else o["Principal_desig"]
    y, m, d = (int(x) for x in o["Last_obs"].split("-"))
    last = jd(y, m, d) if m else np.nan  # the MPC gives a few as only a year ("1996-00-00")
    arc = o.get("Arc_length")
    return (name, o["Perihelion_dist"], o["e"], o["i"], o["Node"], o["Peri"], o["Tp"], o["Epoch"],
            np.nan if arc is None else arc, last)  # fmt: skip


def comet(line):
    """(name, *COLUMNS) of a line of CometEls.txt (the MPC's comet orbit format); None for a parabolic orbit."""
    tp = jd(int(line[14:18]), int(line[19:21]), float(line[22:29]))
    e = float(line[41:49])
    if e == 1:
        return None
    epoch = jd(int(line[81:85]), int(line[85:87]), int(line[87:89])) if line[81:85].strip() else tp
    return (line[102:158].strip(), float(line[30:39]), e, float(line[71:79]), float(line[61:69]), float(line[51:59]),
            tp, epoch, np.nan, np.nan)  # fmt: skip


def jd(year, month, day):
    """Julian date of a (fractional) calendar day."""
    return datetime.date(year, month, 1).toordinal() + 1721424.5 + day - 1


def excluded(el, jd_obs):
    """Orbits too uncertain to count at jd_obs: from an arc under 7 days that ended more than 3 months before it, or
    began more than 3 months after it."""
    first = el["last"] - el["arc"]
    return (el["arc"] < 7) & ((jd_obs - el["last"] > 91) | (first - jd_obs > 91))
