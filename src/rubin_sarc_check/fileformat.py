"""The file-format checks of RULES.md ("File format"). They run before anything else; the first problem stops the run."""

import re
from datetime import UTC, datetime

import numpy as np

from .psv import mjd_utc
from .rules import sep

REQUIRED = ("trkSub", "mode", "stn", "obsTime", "ra", "dec", "rmsRA", "rmsDec", "astCat", "mag", "rmsMag", "band",
            "photCat", "obsSubID")  # fmt: skip
OPTIONAL = ("rmsCorr", "remarks")  # no other column is allowed
FIXED = {
    "mode": {"CCD"},
    "stn": {"X05"},
    "astCat": {"Gaia3"},
    "photCat": {"LSST2502"},
    "band": {"Lu", "Lg", "Lr", "Li", "Lz", "Ly"},
}
DECIMALS = {"ra": 8, "dec": 8, "rmsRA": 4, "rmsDec": 4, "rmsCorr": 4, "mag": 3, "rmsMag": 4}
BLANK_ALLOWED = {"rmsCorr", "mag", "rmsMag", "rmsRA", "rmsDec"}  # a blank rmsRA/rmsDec is handled by --missing-error
POSITIVE = ("rmsRA", "rmsDec", "rmsMag")
OBS_TIME = re.compile(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\.\d{3}Z")
OBS_SUB_ID = re.compile(r"LSST-(DP1-DS|DP1-S|DP2-DS|DP2-S|AP-S|AP-DS)-\d+")
ANY_OBS_SUB_ID = re.compile(r"LSST-[A-Za-z0-9]+-[A-Za-z0-9]+-\d+|X05-.+")  # --any-obssubid
FIRST_NIGHT = datetime(2024, 10, 1, tzinfo=UTC)  # before DP1's first observations
RUBIN_SUBMITTER = "V. Rubin LSST"  # Rubin's own program code
WARN = {"rmsRA": 0.4, "rmsDec": 0.4, "rmsMag": 1.0}  # sanity warn bounds (ssp-submit's)
DUPLICATE_TIME, DUPLICATE_SEP = 1.0, 1.2  # s, arcsec: two rows this close are the same detection
PLAUSIBLE = {"rmsRA": (1e-3, 10.0), "rmsDec": (1e-3, 10.0), "rmsMag": (1e-4, 2.0)}  # median: otherwise a wrong unit


LINE_MAX = 100  # ADES: the longest header value


class FormatError(ValueError):
    pass


def header_blocks(head):
    """{block: (value on the "#" line, [(key, value) of its "!" lines], line number)} of an ADES PSV header."""
    blocks, current = {}, None
    for n, line in enumerate(head[:-1], 1):  # the last line is the column line
        if line.startswith("#"):
            name, _, value = line[1:].strip().partition(" ")
            current = blocks.setdefault(name, (value.strip(), [], n))
        elif line.startswith("!"):
            if current is None:
                raise FormatError(f"line {n}: a '!' line before any '#' block")
            key, _, value = line[1:].strip().partition(" ")
            current[1].append((key, value.strip()))
    return blocks


def check_header(head, rubin_submitter):
    if head[0].strip() != "# version=2022":
        raise FormatError("line 1: the file must start with '# version=2022'")
    blocks = header_blocks(head)

    def need(block, key=None, value=None):
        if block not in blocks:
            raise FormatError(f"the header has no '# {block}' block")
        if key is None:
            return
        values = [v for k, v in blocks[block][1] if k == key]
        if not values or (value is not None and value not in values):
            want = f"'! {key} {value}'" if value is not None else f"a '! {key}' line"
            raise FormatError(f"line {blocks[block][2]}: the '# {block}' block needs {want}")
        return values

    need("observatory", "mpcCode", "X05")
    need("observatory", "name", "Vera C. Rubin Observatory")
    names = need("submitter", "name")
    need("submitter", "institution")
    if RUBIN_SUBMITTER in names and not rubin_submitter:
        raise FormatError(f"line {blocks['submitter'][2]}: the submitter must be you, not '{RUBIN_SUBMITTER}' "
                          "(Rubin's own program code)")  # fmt: skip
    need("observers", "name", "Vera C. Rubin Observatory")
    need("measurers", "name")
    need("telescope", "design", "Modified Paul-Baker")
    need("telescope", "aperture", "8.4")
    need("telescope", "detector", "CCD")
    need("telescope", "name", "Simonyi Survey Telescope - LSSTCam")
    need("software", "astrometry", "LSST Science Pipelines")
    need("software", "photometry", "LSST Science Pipelines")
    need("software", "objectDetection")
    need("fundingSource")
    if not blocks["fundingSource"][0]:
        raise FormatError(f"line {blocks['fundingSource'][2]}: '# fundingSource' needs a value")
    for n, line in enumerate(head[:-1], 1):
        if line.startswith("!") and len(line.rstrip("\n")[1:].strip().partition(" ")[2]) > LINE_MAX:
            raise FormatError(f"line {n}: a header value longer than {LINE_MAX} characters (the ADES limit)")


def check_row(n, row, any_obssubid):
    """One data row (n: its number among the data rows), as {column: text}."""
    where = f"data row {n} ({row['trkSub'] or 'no trkSub'})"
    for c, text in row.items():
        if c in REQUIRED and not text and c not in BLANK_ALLOWED:
            raise FormatError(f"{where}: {c} is blank")
    for c, allowed in FIXED.items():
        if row[c] not in allowed:
            raise FormatError(f"{where}: {c} is '{row[c]}', must be {' or '.join(sorted(allowed))}")
    if not 1 <= len(row["trkSub"]) <= 8:
        raise FormatError(f"{where}: trkSub must be 1 to 8 characters")
    if not OBS_TIME.fullmatch(row["obsTime"]):
        raise FormatError(f"{where}: obsTime '{row['obsTime']}' must be YYYY-MM-DDTHH:MM:SS.sssZ")
    t = datetime.fromisoformat(row["obsTime"])
    if not FIRST_NIGHT <= t <= datetime.now(UTC):
        raise FormatError(f"{where}: obsTime {row['obsTime']} is before Rubin's first data or in the future")
    for c, d in DECIMALS.items():
        text = row.get(c, "")
        if text and not re.fullmatch(rf"-?\d+\.\d{{{d}}}", text):
            raise FormatError(f"{where}: {c} '{text}' must have exactly {d} decimals")
    if not (0 <= float(row["ra"]) < 360 and -90 <= float(row["dec"]) <= 90):
        raise FormatError(f"{where}: ra/dec out of range")
    for c in POSITIVE:
        if row[c] and float(row[c]) <= 0:
            raise FormatError(f"{where}: {c} must be positive")
    if not (ANY_OBS_SUB_ID if any_obssubid else OBS_SUB_ID).fullmatch(row["obsSubID"]):
        products = (
            "any LSST-<A>-<B>-<id> or X05-..." if any_obssubid else "LSST-{DP1-DS,DP1-S,DP2-DS,DP2-S,AP-S,AP-DS}-<id>"
        )
        raise FormatError(f"{where}: obsSubID '{row['obsSubID']}' must be {products}")


def check_trksub_blocks(trk):
    """The rows of each trkSub are one contiguous block."""
    done = set()
    for n, t in enumerate(trk, 1):
        if n > 1 and t != trk[n - 2]:
            done.add(trk[n - 2])
            if t in done:
                raise FormatError(f"data row {n}: trkSub {t} appears again after other rows: a trkSub reused for "
                                  "a second object? (each trkSub's rows must be one block)")  # fmt: skip


def check_near_duplicates(d):
    """No two rows within DUPLICATE_TIME and DUPLICATE_SEP: the same detection twice."""
    t = mjd_utc(d.obsTime) * 86400
    order = np.argsort(t, kind="stable")
    end = np.searchsorted(t[order], t[order] + DUPLICATE_TIME, side="right")
    for a, i in enumerate(order):
        near = order[a + 1 : end[a]]
        close = near[sep(d.ra[i], d.dec[i], d.ra[near], d.dec[near]) <= DUPLICATE_SEP]
        if len(close):
            j = min(close)
            raise FormatError(f"data rows {min(i, j) + 1} and {max(i, j) + 1} are within {DUPLICATE_TIME:g} s and "
                              f"{DUPLICATE_SEP:g}\": the same detection twice?")  # fmt: skip


def validate(psv, any_obssubid=False, rubin_submitter=False):
    """Check the file's header, columns and values; raise FormatError at the first problem. Returns warnings."""
    check_header(psv.head, rubin_submitter)
    names = [c.strip() for c in psv.head[-1].split("|")]
    missing = [c for c in REQUIRED if c not in names]
    if missing:
        raise FormatError(f"the column line lacks {', '.join(missing)}")
    extra = [c for c in names if c not in REQUIRED + OPTIONAL]
    if extra:
        raise FormatError(f"the column line has {', '.join(extra)}: only {', '.join(OPTIONAL)} may be added")
    seen = {}
    for n, line in enumerate(psv.lines, 1):
        row = dict(zip(names, (c.strip() for c in line.rstrip("\n").split("|")), strict=True))
        check_row(n, row, any_obssubid)
        if row["obsSubID"] in seen:
            raise FormatError(
                f"data row {n}: obsSubID {row['obsSubID']} already appears in data row {seen[row['obsSubID']]}"
            )
        seen[row["obsSubID"]] = n
    check_trksub_blocks(psv.data.trkSub)
    check_near_duplicates(psv.data)
    warnings = []
    for c, (lo, hi) in PLAUSIBLE.items():
        x = np.array([float(v) for v in psv.data[c] if v != ""], dtype=float)
        x = x[~np.isnan(x)]  # blanks are "" (rmsMag) or NaN (rmsRA, rmsDec)
        if len(x) and not lo <= np.median(x) <= hi:
            raise FormatError(f"the median {c} is {np.median(x):g}, outside {lo:g} to {hi:g}: is it in the wrong unit?")
        if len(x) and (big := int((x > WARN[c]).sum())):
            warnings.append(f"{big} row(s) have {c} above {WARN[c]:g}")
    return warnings
