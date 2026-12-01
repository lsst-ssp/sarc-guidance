"""End-to-end tests: real Rubin rows through the command line. Runs that reach the rules fit orbits, so they need
layup's data; format problems stop the run before that."""

import csv
import math
from pathlib import Path

import pytest

from rubin_sarc_check.cli import main

DATA = Path(__file__).parent / "data"
EXAMPLE = (DATA / "example.psv").read_text()  # the guidance page's example
FIRST_ROW = "|0.0215|0.0270|-0.1025|"  # rmsRA, rmsDec, rmsCorr of its first data row


def run(tmp_path, psv, *args):
    rc = main([str(psv), "--report", str(tmp_path / "report.csv"), "--psv-out", str(tmp_path / "out.psv"), *args])
    lines = (tmp_path / "report.csv").read_text().splitlines()
    assert lines[0].startswith("# rubin-sarc-check ") and "(commit " in lines[0]  # every output says what made it
    return rc, {r["trkSub"]: r for r in csv.DictReader(lines[1:])}


def cells(path):
    lines = [x for x in path.read_text().splitlines() if x[0] not in "#!"]
    names = [c.strip() for c in lines[0].split("|")]
    return [dict(zip(names, (c.strip() for c in x.split("|")), strict=True)) for x in lines[1:]]


def edited(tmp_path, old, new):
    assert EXAMPLE.count(old) == 1
    (psv := tmp_path / "edited.psv").write_text(EXAMPLE.replace(old, new))
    return psv


def test_page_example_passes_and_is_sent_with_the_floors(tmp_path):
    rc, report = run(tmp_path, DATA / "example.psv")
    assert rc == 0
    assert {t: r["branch"] for t, r in report.items()} == {"AA00001": "asteroid", "AA00002": "tno"}
    # AA00001 goes to out.psv and the TNO AA00002 to out.tno.psv, each file stamped with what it holds.
    assert {r["trkSub"] for r in cells(tmp_path / "out.psv")} == {"AA00001"}
    assert {r["trkSub"] for r in cells(tmp_path / "out.tno.psv")} == {"AA00002"}
    assert "this file: non-TNO linkages" in (tmp_path / "out.psv").read_text()
    assert "this file: TNO linkages" in (tmp_path / "out.tno.psv").read_text()
    for f in ("out.psv", "out.tno.psv"):  # what the checker writes passes its own format checks
        assert main([str(tmp_path / f), "--report", str(tmp_path / "again.csv")]) == 0
    # Every row goes to the MPC (AA00001 has only tracklet nights, AA00002 is a TNO), as read except for the
    # default floors (0.01" on rmsRA/rmsDec, rmsCorr rescaled to keep the covariance; 0.01 mag on rmsMag).
    before = cells(DATA / "example.psv")
    after = cells(tmp_path / "out.psv") + cells(tmp_path / "out.tno.psv")
    assert len(before) == len(after)
    floored = ("rmsRA", "rmsDec", "rmsCorr", "rmsMag")
    for b, a in zip(before, after, strict=True):
        ra, dec = math.hypot(float(b["rmsRA"]), 0.01), math.hypot(float(b["rmsDec"]), 0.01)
        assert (float(a["rmsRA"]), float(a["rmsDec"])) == (round(ra, 4), round(dec, 4))
        assert float(a["rmsCorr"]) == round(
            float(b["rmsCorr"]) * float(b["rmsRA"]) * float(b["rmsDec"]) / (ra * dec), 4
        )
        assert float(a["rmsMag"]) == round(math.hypot(float(b["rmsMag"]), 0.01), 4)
        assert {k: v for k, v in a.items() if k not in floored} == {k: v for k, v in b.items() if k not in floored}
    rc, _ = run(tmp_path, DATA / "example.psv", "--error-floor", "0", "--mag-floor", "0")
    out = (tmp_path / "out.psv").read_text().splitlines(keepends=True)
    out += [x for x in (tmp_path / "out.tno.psv").read_text().splitlines(keepends=True) if x[0] not in "#!"][1:]
    first = next(i for i, x in enumerate(out) if x.startswith("! line Checked by rubin-sarc-check "))
    stamp = out[first : next(i for i in range(first, len(out)) if not out[i].startswith("! line"))]
    assert "--error-floor 0.0 " in " ".join(stamp)
    assert all(len(x.rstrip("\n")) - len("! line ") <= 100 for x in stamp)  # the ADES limit
    # With no floors, every row is as read (the two files together); the stamp ends the "# comment" block.
    assert [x for x in out if x not in stamp] == EXAMPLE.splitlines(keepends=True)


def test_blank_error_stops_the_run_unless_weighted(tmp_path, capsys):
    psv = edited(tmp_path, FIRST_ROW, "|      |0.0270|-0.1025|")
    assert main([str(psv)]) == 2 and "blank rmsRA" in capsys.readouterr().err
    rc, _ = run(tmp_path, psv, "--missing-error", "0.1")
    assert rc == 0
    blank = [r for r in cells(tmp_path / "out.psv") if r["rmsRA"] == ""]
    # The floor fills no blank; rmsDec still gets it, and rmsCorr (meaningless without rmsRA) is left as read.
    assert (
        len(blank) == 1 and blank[0]["rmsDec"] == f"{math.hypot(0.0270, 0.01):.4f}" and blank[0]["rmsCorr"] == "-0.1025"
    )


@pytest.mark.parametrize(
    ("old", "new", "message", "override"),
    [
        ("  4.03074230|", "   4.0307423|", "ra '4.0307423' must have exactly 8 decimals", None),
        ("LSST-DP2-S-746067029673903933", "LSST-NV-S-746067029673903933", "obsSubID", "--any-obssubid"),
        ("! name A. Astronomer\n! institution", "! name V. Rubin LSST\n! institution", "not 'V. Rubin LSST'",
         "--rubin-submitter"),
        ("! detector CCD", "! detector CMOS", "'! detector CCD'", None),
        ("! line Rubin DP2 Sources", "! line Rubin DP2 Sources" + " x" * 50, "longer than 100", None),
        ("0.0423|  Lg|", "0.0423|   g|", "band is 'g'", None),
    ],
)  # fmt: skip
def test_format_problems_stop_the_run(tmp_path, capsys, old, new, message, override):
    psv = edited(tmp_path, old, new)
    assert main([str(psv)]) == 2 and message in capsys.readouterr().err
    if override:
        rc, _ = run(tmp_path, psv, override)
        assert rc == 0
