"""ADES PSV in and out. Rows are written back exactly as read."""

from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

NUMERIC = ("ra", "dec", "rmsRA", "rmsDec")  # parsed as floats; a blank is NaN
MJD0 = datetime(1858, 11, 17, tzinfo=UTC)


@dataclass
class Psv:
    head: list[str]  # header lines and the column line, verbatim
    lines: list[str]  # data rows, verbatim
    data: np.recarray  # one record per data row: NUMERIC as floats, the rest as strings


def read(path):
    with open(path) as f:
        lines = f.read().splitlines(keepends=True)
    k = next(i for i, line in enumerate(lines) if line[0] not in "#!")
    names = [c.strip() for c in lines[k].split("|")]
    rows = [line for line in lines[k + 1 :] if line.strip()]
    cols = [np.array(c, dtype=object) for c in zip(*([c.strip() for c in r.split("|")] for r in rows), strict=True)]
    cols = [
        np.array([float(x) if x else np.nan for x in c]) if n in NUMERIC else c
        for n, c in zip(names, cols, strict=True)
    ]
    return Psv(lines[: k + 1], rows, np.rec.fromarrays(cols, names=names))


def write(path, psv, rows):
    """Write the header and the given data rows (indices), in file order."""
    with open(path, "w") as f:
        f.writelines(psv.head)
        f.writelines(psv.lines[i] for i in sorted(rows))


def mjd_utc(obs_time):
    """MJD (UTC) of ADES obsTimes."""
    return np.array([(datetime.fromisoformat(t) - MJD0).total_seconds() / 86400 for t in obs_time])
