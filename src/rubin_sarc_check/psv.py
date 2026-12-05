"""ADES PSV in and out. Rows are written back as read, except for the error floor (text)."""

import re
import textwrap
from dataclasses import dataclass
from datetime import UTC, datetime

import numpy as np

NUMERIC = ("ra", "dec", "rmsRA", "rmsDec")  # parsed as floats; a blank is NaN
LINE_MAX = 100  # ADES: the longest value of a header "! line"
MJD0 = datetime(1858, 11, 17, tzinfo=UTC)
# Lines of the checker's own (SIGNING.md, and ades-sign's SPEC.md), as they look once their white space is collapsed and their case lowered:
# a signature block's, and the first and last of its stamp.
SIGNATURE, STAMP, STAMP_END = "! line x-ades-sig:", "! line checked by", "! line this file:"


@dataclass
class Psv:
    head: list[str]  # header lines and the column line, verbatim
    lines: list[str]  # data rows, verbatim
    data: np.recarray  # one record per data row: NUMERIC as floats, the rest as strings


def read(path):
    with open(path) as f:
        lines = re.findall(r"[^\n]*\n|[^\n]+\Z", f.read())  # on line feeds only, as X-ADES-SIG does
    k = next(i for i, line in enumerate(lines) if line[0] not in "#!")
    second = next((i for i in range(k + 1, len(lines)) if lines[i][:1] in ("#", "!")), None)
    if second is not None:
        raise ValueError(f"line {second + 1}: a second header; files of several blocks are not supported: split them")
    names = [c.strip() for c in lines[k].split("|")]
    rows = [line for line in lines[k + 1 :] if line.strip()]
    cols = [np.array(c, dtype=object) for c in zip(*([c.strip() for c in r.split("|")] for r in rows), strict=True)]
    cols = [
        np.array([float(x) if x else np.nan for x in c]) if n in NUMERIC else c
        for n, c in zip(names, cols, strict=True)
    ]
    return Psv(lines[: k + 1], rows, np.rec.fromarrays(cols, names=names))


def text(psv, rows, error_floor, mag_floor, comments):
    """The file to write: the header, with each of comments as "! line"s of its "# comment" block, and the given
    data rows (indices) in file order, with error_floor (arcsec) added in quadrature to rmsRA and rmsDec, rmsCorr
    rescaled to keep the covariance, and mag_floor (mag) added in quadrature to rmsMag. Blank values stay blank."""
    names = list(psv.data.dtype.names)
    head = without_stamps([x for x in psv.head if not plain(x).startswith(SIGNATURE)])  # a new file: old ones void
    rows = (psv.lines[i].rstrip("\n") + "\n" for i in sorted(rows))  # the last row ends with a newline too
    return "".join(with_comments(head, comments)) + "".join(with_floor(r, names, error_floor, mag_floor) for r in rows)


def without_stamps(head):
    """head without the checker's stamps (SIGNING.md), and anything like one, whatever its case and spacing: each a
    "Checked by" line and the "! line"s after it, up to its "this file:" line or the end of its block."""
    out, inside = [], False
    for x in head:
        inside = plain(x).startswith(STAMP) or (inside and plain(x).startswith("! line"))
        if not inside and not plain(x).startswith(STAMP_END):
            out.append(x)
        inside = inside and not plain(x).startswith(STAMP_END)
    return out


def plain(line):
    """line with its white space collapsed and its case lowered."""
    return " ".join(line.split()).lower()


def opens_comment(line):
    """Whether a line opens a "# comment" block: "#" and "comment", separated by spaces or tabs (as X-ADES-SIG)."""
    return re.fullmatch(r"[ \t]*#[ \t]+comment[ \t\r]*\n?", line) is not None


def with_comments(head, comments):
    """head with comments ending its "# comment" block (or in a new block before the column line), each starting
    a "! line" entry of its own and wrapped into entries of at most LINE_MAX characters."""
    line = [f"! line {x}\n" for c in comments for x in textwrap.wrap(c, LINE_MAX, break_on_hyphens=False)]
    start = next((i for i, x in enumerate(head) if opens_comment(x)), None)  # as X-ADES-SIG's
    if start is None:
        return head[:-1] + ["# comment\n", *line, head[-1]]
    end = start + 1
    while head[end].startswith("!"):
        end += 1
    return head[:end] + line + head[end:]


def with_floor(line, names, floor, mag_floor):
    cells = line.rstrip("\n").split("|")
    cell = {n: c.strip() for n, c in zip(names, cells, strict=True)}
    old = {n: float(cell[n]) for n in ("rmsRA", "rmsDec") if cell[n]}
    new = {n: np.hypot(v, floor) for n, v in old.items()}
    if cell.get("rmsMag"):
        new["rmsMag"] = np.hypot(float(cell["rmsMag"]), mag_floor)
    if (floor == 0 and mag_floor == 0) or not new:
        return line
    if cell.get("rmsCorr") and len(old) == 2:
        new["rmsCorr"] = float(cell["rmsCorr"]) * old["rmsRA"] * old["rmsDec"] / (new["rmsRA"] * new["rmsDec"])
    for n, v in new.items():
        k = names.index(n)
        cells[k] = f"{v:.4f}".rjust(len(cells[k]))
    return "|".join(cells) + "\n"


def mjd_utc(obs_time):
    """MJD (UTC) of ADES obsTimes."""
    return np.array([(datetime.fromisoformat(t) - MJD0).total_seconds() / 86400 for t in obs_time])
