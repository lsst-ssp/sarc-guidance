"""Rubin verification (RULES.md, "Rubin verification"): every row checked against ssp.SubmittableSources by its
obsSubID. Rubin staff only: it needs Rubin's database settings (CONFIG) and a password (MAINTAINING.md)."""

import math
import os
import tomllib
from pathlib import Path

import numpy as np

from .psv import mjd_utc
from .rules import sep

CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "rubin-sarc-check" / "config.toml"
ENV = {"host": "SSP_CH_HOST", "port": "SSP_CH_PORT", "database": "SSP_CH_DATABASE", "user": "SSP_CH_USER"}
CHPASS = Path.home() / ".chpass"
COLUMNS = ("midpointMjdTai", "ra", "dec", "raErr", "decErr", "ra_dec_Cov", "psfMag", "psfMagErr", "band")
TOLERANCE = {"obsTime": 1e-3, "position": 1e-3, "rmsRA": 1e-4, "rmsDec": 1e-4, "rmsCorr": 1e-4, "mag": 1e-3,
             "rmsMag": 1e-4}  # seconds, arcsec, arcsec, arcsec, -, mag, mag  # fmt: skip


def settings():
    """{host, port, database, user, password}: the [rubin] section of CONFIG (port 8123 if not given), each
    overridden by its SSP_CH_* variable; the password from SSP_CH_PASSWORD, else from ~/.chpass."""
    s = {"port": 8123} | (tomllib.loads(CONFIG.read_text())["rubin"] if CONFIG.exists() else {})
    s |= {k: os.environ[v] for k, v in ENV.items() if v in os.environ}
    missing = [k for k in ENV if k not in s]
    if missing:
        raise ValueError(f"--rubin-verify needs {', '.join(missing)} in the [rubin] section of {CONFIG}")
    s["port"] = int(s["port"])
    s["password"] = os.environ.get("SSP_CH_PASSWORD") or chpass(s)
    return s


def chpass(s):
    """The password of the ~/.chpass line (pgpass format: host:port:database:user:password, * for any) for s."""
    want = (s["host"], str(s["port"]), s["database"], s["user"])
    for line in CHPASS.read_text().splitlines() if CHPASS.exists() else []:
        *fields, password = line.split(":", 4)
        if all(f in (w, "*") for f, w in zip(fields, want, strict=True)):
            return password
    raise ValueError(f"--rubin-verify: no password in SSP_CH_PASSWORD, nor for {':'.join(want)} in {CHPASS}")


def connect():
    import clickhouse_connect
    import urllib3

    s = settings()
    # A pool of our own, so the connection is direct: clickhouse-connect would otherwise use any http_proxy/https_proxy
    # set in the environment.
    return clickhouse_connect.get_client(
        host=s["host"],
        port=s["port"],
        username=s["user"],
        password=s["password"],
        database=s["database"],
        pool_mgr=urllib3.PoolManager(),
    )


def key(obs_sub_id):
    """(processing, id) of an obsSubID LSST-<processing>-<id>; None for any other (e.g. X05-...)."""
    head, _, id = obs_sub_id.rpartition("-")
    return (head[5:], int(id)) if head.startswith("LSST-") and id.isdigit() else None


def lookup(client, keys):
    """{(processing, id): {column: value}} of the rows of ssp.SubmittableSources with those keys."""
    client.command("CREATE TEMPORARY TABLE want (processing String, id Int64)")
    client.insert("want", list(keys), column_names=["processing", "id"])
    # The id-only IN lets every branch of the view use its primary key; the tuple IN then filters exactly.
    q = client.query(
        f"SELECT processing, id, {', '.join(COLUMNS)} FROM ssp.SubmittableSources "
        "WHERE id IN (SELECT id FROM want) AND (processing, id) IN (SELECT processing, id FROM want)"
    )
    return {(r[0], r[1]): dict(zip(COLUMNS, r[2:], strict=True)) for r in q.result_rows}


def expected(db):
    """The PSV values the guidance asks for, from a database row (None where the database has NULL)."""
    ra_err, dec_err, cov = db["raErr"], db["decErr"], db["ra_dec_Cov"]
    return {
        "rmsRA": None if ra_err is None else 3600 * ra_err,
        "rmsDec": None if dec_err is None else 3600 * dec_err,
        "rmsCorr": None if None in (ra_err, dec_err, cov) else cov / (ra_err * dec_err),
        "mag": db["psfMag"],
        "rmsMag": db["psfMagErr"],
    }


def missing(x):
    """A blank PSV value ("" or NaN) or a NULL in the database (None)."""
    return x is None or x == "" or (isinstance(x, float) and math.isnan(x))


def disagree(value, want, tolerance):
    """Whether a PSV value (text or float) disagrees with the database's."""
    if missing(value) or missing(want):
        return missing(value) != missing(want)
    return abs(float(value) - want) > tolerance


def compare(psv, found):
    """[(row index, field, PSV value, database value)] for every row that is not found or disagrees."""
    from astropy.time import Time

    d = psv.data
    keys = [key(x) for x in d.obsSubID]
    rows = [found.get(k) for k in keys]
    seen = np.array([r is not None for r in rows])
    dt = np.full(len(rows), np.nan)  # seconds, PSV minus database
    if seen.any():
        tai = Time([r["midpointMjdTai"] for r in rows if r], format="mjd", scale="tai")
        dt[seen] = 86400 * (mjd_utc(d.obsTime[seen]) - tai.utc.mjd)
    out = []
    for i, db in enumerate(rows):
        if db is None:
            out.append((i, "not found", d.obsSubID[i], ""))
            continue
        if abs(dt[i]) > TOLERANCE["obsTime"]:
            out.append((i, "obsTime", d.obsTime[i], f"{dt[i]:+.3f} s"))
        if sep(d.ra[i], d.dec[i], db["ra"], db["dec"]) > TOLERANCE["position"]:
            out.append((i, "position", f"{d.ra[i]} {d.dec[i]}", f"{db['ra']} {db['dec']}"))
        for field, want in expected(db).items():
            value = d[field][i] if field in d.dtype.names else ""  # rmsCorr is optional
            if disagree(value, want, TOLERANCE[field]):
                out.append((i, field, value, want))
        if d.band[i] != f"L{db['band']}":
            out.append((i, "band", d.band[i], db["band"]))
    return out


def verify(psv):
    """compare(), against the database."""
    keys = {k for k in map(key, psv.data.obsSubID) if k}
    found = lookup(connect(), keys) if keys else {}
    return compare(psv, found)
