"""End-to-end tests: real Rubin rows through the command line. They fit orbits, so they need layup's data."""

import csv
import math
from pathlib import Path

import pytest

from rubin_sarc_check.cli import main

DATA = Path(__file__).parent / "data"


def run(tmp_path, psv, *args):
    rc = main([str(psv), "--report", str(tmp_path / "report.csv"), "--psv-out", str(tmp_path / "out.psv"), *args])
    lines = (tmp_path / "report.csv").read_text().splitlines()
    assert lines[0].startswith("# rubin-sarc-check ") and "(commit " in lines[0]  # every output says what made it
    return rc, {r["trkSub"]: r for r in csv.DictReader(lines[1:])}


def cells(path):
    lines = [x for x in path.read_text().splitlines() if x[0] not in "#!"]
    names = [c.strip() for c in lines[0].split("|")]
    return [dict(zip(names, (c.strip() for c in x.split("|")), strict=True)) for x in lines[1:]]


def test_page_example_passes_and_is_sent_with_the_error_floor(tmp_path):
    rc, report = run(tmp_path, DATA / "example.psv")
    assert rc == 0
    assert {t: r["branch"] for t, r in report.items()} == {"AA00001": "asteroid", "AA00002": "tno"}
    # AA00001 has only tracklet nights and AA00002 is a TNO: every row goes to the MPC, as read except for the
    # default 0.01" floor on rmsRA/rmsDec and rmsCorr rescaled to keep the covariance.
    before, after = cells(DATA / "example.psv"), cells(tmp_path / "out.psv")
    assert len(before) == len(after)
    for b, a in zip(before, after, strict=True):
        for c in ("rmsRA", "rmsDec"):
            assert float(a[c]) == round(math.hypot(float(b[c]), 0.01), 4)
        cov = float(b["rmsCorr"]) * float(b["rmsRA"]) * float(b["rmsDec"])
        assert float(a["rmsCorr"]) == round(
            cov / (math.hypot(float(b["rmsRA"]), 0.01) * math.hypot(float(b["rmsDec"]), 0.01)), 4
        )
        assert {k: v for k, v in a.items() if k not in ("rmsRA", "rmsDec", "rmsCorr")} == {
            k: v for k, v in b.items() if k not in ("rmsRA", "rmsDec", "rmsCorr")
        }
    rc, _ = run(tmp_path, DATA / "example.psv", "--error-floor", "0")
    out = (tmp_path / "out.psv").read_text().splitlines(keepends=True)
    stamp = [x for x in out if x.startswith("! line Checked by rubin-sarc-check ")]
    assert len(stamp) == 1 and "--error-floor 0.0 " in stamp[0]
    # The example has no "# comment" block: one is added before the column line; all else is as read.
    assert out[out.index(stamp[0]) - 1] == "# comment\n"
    assert [x for x in out if x not in stamp and x != "# comment\n"] == (DATA / "example.psv").read_text().splitlines(
        keepends=True
    )


def test_blank_error_stops_the_run_unless_weighted(tmp_path):
    psv = tmp_path / "blank.psv"
    text = (DATA / "example.psv").read_text()
    assert text.count("|0.0257|0.0305|") == 1
    psv.write_text(text.replace("|0.0257|0.0305|", "|      |0.0305|"))
    with pytest.raises(SystemExit, match="blank rmsRA"):
        main([str(psv)])
    rc, _ = run(tmp_path, psv, "--missing-error", "0.1")
    assert rc == 0
    blank = [r for r in cells(tmp_path / "out.psv") if r["rmsRA"] == ""]
    # The floor fills no blank; rmsDec still gets it, and rmsCorr (meaningless without rmsRA) is left as read.
    assert len(blank) == 1 and blank[0]["rmsDec"] == "0.0321" and blank[0]["rmsCorr"] == "-0.0872"
