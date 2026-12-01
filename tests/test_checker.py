"""End-to-end tests: real Rubin rows through the command line. They fit orbits, so they need layup's data."""

import csv
from pathlib import Path

import pytest

from rubin_sarc_check.cli import main

DATA = Path(__file__).parent / "data"


def run(tmp_path, psv, *args):
    rc = main([str(psv), "--report", str(tmp_path / "report.csv"), "--psv-out", str(tmp_path / "out.psv"), *args])
    return rc, {r["trkSub"]: r for r in csv.DictReader(open(tmp_path / "report.csv"))}


def test_page_example_passes_and_is_sent_verbatim(tmp_path):
    rc, report = run(tmp_path, DATA / "example.psv")
    assert rc == 0
    assert {t: r["branch"] for t, r in report.items()} == {"AA00001": "asteroid", "AA00002": "tno"}
    # AA00001 has only tracklet nights and AA00002 is a TNO: every row goes to the MPC, unchanged.
    assert (tmp_path / "out.psv").read_text() == (DATA / "example.psv").read_text()


def test_blank_error_stops_the_run_unless_weighted(tmp_path):
    psv = tmp_path / "blank.psv"
    text = (DATA / "example.psv").read_text()
    assert text.count("|0.0257|0.0305|") == 1
    psv.write_text(text.replace("|0.0257|0.0305|", "|      |0.0305|"))
    with pytest.raises(SystemExit, match="blank rmsRA"):
        main([str(psv)])
    rc, _ = run(tmp_path, psv, "--missing-error", "0.1")
    assert rc == 0
