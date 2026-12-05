"""End-to-end tests: real Rubin rows through the command line. Runs that reach the rules fit orbits, so they need
layup's data; format problems stop the run before that."""

import base64
import csv
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pytest
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519

from rubin_sarc_check import catalogue, cli, database, known, psv, sigcli, signing


def main(argv):
    """The command line; without the known-object check (it downloads the MPC's catalogue) unless a test asks."""
    return cli.main(argv if "--known-objects" in argv else [*argv, "--skip-known-objects"])


DATA = Path(__file__).parent / "data"
EXAMPLE = (DATA / "example.psv").read_text()  # the guidance page's example
FIRST_ROW = "|0.0215|0.0270|-0.1025|"  # rmsRA, rmsDec, rmsCorr of its first data row
# Its first row again, 0.4 s later and 0.3" away, as a DiaSource: the same detection twice.
AGAIN = (
    "AA00001| CCD|X05|2025-11-15T01:57:09.945Z|  4.03074240|-39.70818066|0.0215|0.0270|-0.1025| Gaia3|22.942|0.0423|"
    "  Lg|LSST2502|LSST-DP2-DS-746067029673903933\n"
)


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
        ("LSST-DP2-S-746067029673903933\n", "LSST-DP2-S-746067029673903933\n" + AGAIN,
         "data rows 1 and 2 are within 1 s and 1.2\"", None),
        ("AA00002| CCD|X05|2025-07-20T09:16:02.090Z", "AA00001| CCD|X05|2025-07-20T09:16:02.090Z",
         "trkSub AA00001 appears again", None),  # a trkSub reused for a second object
        ("\nAA00002| CCD|X05|2025-07-05T08:40:56.216Z", "\n" + "".join(EXAMPLE.splitlines(keepends=True)[1:24])
         + "AA00002| CCD|X05|2025-07-05T08:40:56.216Z", "line 33: a second header", None),  # valid ADES, not ours
    ],
)  # fmt: skip
def test_format_problems_stop_the_run(tmp_path, capsys, old, new, message, override):
    psv = edited(tmp_path, old, new)
    assert main([str(psv)]) == 2 and message in capsys.readouterr().err
    if override:
        rc, _ = run(tmp_path, psv, override)
        assert rc == 0


def test_only_rmscorr_and_remarks_may_be_added(tmp_path, capsys):
    assert main([str(edited(tmp_path, "|rmsCorr|", "|notes  |"))]) == 2 and "has notes" in capsys.readouterr().err
    rc, _ = run(tmp_path, edited(tmp_path, "|rmsCorr|", "|remarks|"))
    assert rc == 0


def recorded(client, keys):
    """database.lookup, from the rows recorded for the example (tests/data/example.db.csv)."""
    with open(DATA / "example.db.csv") as f:
        rows = {
            (r["processing"], int(r["id"])): {
                c: r[c] if c == "band" else float(r[c]) if r[c] else None for c in database.COLUMNS
            }
            for r in csv.DictReader(f)
        }
    return {k: rows[k] for k in keys if k in rows}


@pytest.fixture
def offline(monkeypatch):
    """--rubin-verify against the recorded rows, with no database."""
    monkeypatch.setattr(database, "connect", lambda: None)
    monkeypatch.setattr(database, "lookup", recorded)


def test_rubin_verification_passes_the_page_example(tmp_path, offline):
    rc, report = run(tmp_path, DATA / "example.psv", "--rubin-verify")
    assert rc == 0 and all(r["result"] == "pass" for r in report.values())
    assert "--rubin-verify" in (tmp_path / "out.psv").read_text()


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        (FIRST_ROW, "|0.0237|0.0270|-0.1025|", "rmsRA"),  # sent with the 0.01" floor already added
        ("2025-11-15T01:57:09.545Z", "2025-11-15T01:57:46.545Z", "obsTime"),  # TAI written as UTC
        ("LSST-DP2-S-746067029673903933", "LSST-DP2-S-746067029673903934", "not found"),
        ("|22.942|0.0423|  Lg|", "|22.942|0.0423|  Lr|", "band"),
    ],
)  # fmt: skip
def test_rubin_verification_fails_the_linkage_and_writes_nothing(tmp_path, offline, old, new, field):
    rc, report = run(tmp_path, edited(tmp_path, old, new), "--rubin-verify", "--rubin-report", str(tmp_path / "r.csv"))
    assert rc == 1
    assert "database" in report["AA00001"]["failed"].split() and report["AA00002"]["result"] == "pass"
    assert not (tmp_path / "out.psv").exists() and not (tmp_path / "out.tno.psv").exists()  # all or nothing
    lines = (tmp_path / "r.csv").read_text().splitlines()
    assert [r["field"] for r in csv.DictReader(lines[1:])] == [field]


def test_rubin_verification_live():
    """The recorded rows are still what the database holds (Rubin staff only: skipped without its settings)."""
    pytest.importorskip("clickhouse_connect")
    try:
        database.settings()
    except (OSError, ValueError):
        pytest.skip("no settings or password for Rubin's database")
    example = psv.read(DATA / "example.psv")
    keys = {database.key(x) for x in example.data.obsSubID}
    found = database.lookup(database.connect(), keys)
    assert found == recorded(None, keys) and database.compare(example, found) == []


def test_comment_is_optional_and_gains_the_stamp(tmp_path):
    rc, _ = run(tmp_path, edited(tmp_path, "# comment\n! line Rubin DP2 Sources\n", ""))
    out = (tmp_path / "out.psv").read_text()
    assert rc == 0 and "# comment\n! line Checked by rubin-sarc-check " in out


def test_alert_stream_linkages_pass_only_if_urgent(tmp_path):
    psv = edited(tmp_path, "LSST-DP2-S-746067029673903933", "LSST-AP-DS-746067029673903933")
    rc, report = run(tmp_path, psv)
    assert rc == 1 and report["AA00001"]["failed"] == "alert-stream" and report["AA00002"]["result"] == "pass"
    assert not (tmp_path / "out.psv").exists() and not (tmp_path / "out.tno.psv").exists()  # all or nothing
    rc, _ = run(tmp_path, psv, "--this-is-urgent")
    assert rc == 0 and "--this-is-urgent" in (tmp_path / "out.psv").read_text()


def recorded_jpl(shift=0.0):
    """JPL's two services, answering from tests/data/example.jpl.json, with every prediction moved shift arcsec
    north."""
    answers = json.loads((DATA / "example.jpl.json").read_text())  # both of the example's objects are known

    def identify(jd, ra, dec):
        return [(n, a, d + shift / 3600) for n, a, d in answers["identify"][f"{jd:.8f}"]]

    def ephemeris(name, jds):
        return [(a, d + shift / 3600) for a, d in answers["horizons"][f"{name} @ {' '.join(f'{j:.8f}' for j in jds)}"]]

    return identify, ephemeris


def test_known_objects_pass_only_if_urgent(tmp_path, monkeypatch):
    monkeypatch.setitem(known.SERVICES, "jpl", recorded_jpl())
    rc, report = run(tmp_path, DATA / "example.psv", "--known-objects", "jpl")
    assert rc == 1 and {t: (r["failed"], r["known"]) for t, r in report.items()} == {
        "AA00001": ("known-object", "2012 LL5"),
        "AA00002": ("known-object", "2025 NQ557"),
    }
    rc, report = run(tmp_path, DATA / "example.psv", "--known-objects", "jpl", "--this-is-urgent")
    assert rc == 0 and report["AA00001"]["known"] == "2012 LL5"
    # The same objects predicted 10" farther north are no match.
    monkeypatch.setitem(known.SERVICES, "jpl", recorded_jpl(shift=10))
    rc, report = run(tmp_path, DATA / "example.psv", "--known-objects", "jpl")
    assert rc == 0 and report["AA00001"]["known"] == ""


def small_catalogue(cache, monkeypatch, arc=None, last=None):
    """A cache directory holding layup's data, with tests/data/example.catalogue.json in place of the MPC's
    catalogue; optionally with every orbit from an arc of arc days that ended at last (JD)."""
    from layup.utilities.cache_location import default_cache_dir

    cache.mkdir()
    for f in (f for f in default_cache_dir().iterdir() if f.name != "mpc"):  # the real catalogue stays out
        (cache / f.name).symlink_to(f)
    c = json.loads((DATA / "example.catalogue.json").read_text())
    rows = [tuple(math.nan if x is None else x for x in r[1:]) for r in c["rows"]]
    el = np.array(rows, [(n, "f8") for n in c["columns"][1:]])
    if arc is not None:
        el["arc"], el["last"] = arc, last
    names = np.array([r[0] for r in c["rows"]])
    monkeypatch.setattr(catalogue, "load", lambda cache_dir: (names, el, "test"))
    return str(cache)


def test_known_objects_local(tmp_path, monkeypatch, capsys):
    local = ("--known-objects", "local", "--jobs", "2", "--cache-dir")
    rc, report = run(tmp_path, DATA / "example.psv", *local, small_catalogue(tmp_path / "a", monkeypatch))
    assert rc == 1 and {t: (r["failed"], r["known"]) for t, r in report.items()} == {
        "AA00001": ("known-object", "2012 LL5"),
        "AA00002": ("known-object", "2025 NQ557"),
    }
    assert "FAIL AA00001: known-object (2012 LL5)\n" in capsys.readouterr().out  # says which object
    assert "(MPC catalogue downloaded test)" in (tmp_path / "report.csv").read_text().splitlines()[0]
    # Orbits from a 3-day arc that ended years before the data are too uncertain to count.
    rc, report = run(tmp_path, DATA / "example.psv", *local, small_catalogue(tmp_path / "b", monkeypatch, 3, 2457000.5))
    assert rc == 0 and report["AA00001"]["known"] == report["AA00002"]["known"] == ""


@pytest.fixture(scope="module")
def signed(tmp_path_factory):
    """The guidance example's non-TNO file as the checker writes it, signed by a composite Rubin key; the path of a
    key list holding that key; and its private keys. The input carries a stamp of its own, planted by the submitter."""
    d = tmp_path_factory.mktemp("signed")
    rubin = signing.new_key(signing.COMPOSITE, d / "rubin.pem", "a passphrase")  # encrypted, as SIGNING.md states
    (d / "keys.json").write_text(json.dumps({"keys": [signing.key_entry("rubin-test", "rubin", rubin, EXPIRES)]}))
    planted = (  # the submitter's own stamp, and look-alikes in other case and spacing
        "! line Checked by a planted stamp --rubin-verify\n! line this file: anything\n"
        "!  line checked by a planted look-alike\n! line\tChecked by another planted one\n"
    )
    (d / "in.psv").write_text(EXAMPLE.replace("! line Rubin DP2 Sources\n", f"! line Rubin DP2 Sources\n{planted}"))
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv(signing.PASSPHRASE, "a passphrase")
        mp.setattr(database, "connect", lambda: None)
        mp.setattr(database, "lookup", recorded)
        argv = [str(d / "in.psv"), "--psv-out", str(d / "out.psv"), "--sign", str(d / "rubin.pem")]
        assert main([*argv, "--rubin-verify"]) == 0
    return (d / "out.psv").read_bytes(), d / "keys.json", rubin


def verified(data, keys, tmp_path, capsys):
    (tmp_path / "file.psv").write_bytes(data)
    rc = sigcli.verify([str(tmp_path / "file.psv"), "--keys", str(keys)])
    return rc == 0, capsys.readouterr().out


def without(data, prefix):
    return b"".join(x for x in data.splitlines(keepends=True) if not x.startswith(prefix))


def after_block(data, lines):
    """data with lines added at the end of its signature block."""
    at = data.index(b"\n", data.rindex(b"! line RUBIN-SIG:")) + 1
    return data[:at] + b"".join(lines) + data[at:]


ACCEPTED = "a current rubin key (ed25519, mldsa65-ed25519-sha512, ml-dsa-65)"
EXPIRES = "2099-01-01"  # test keys expire after the tests


def test_signature_catches_tampering(signed, tmp_path, capsys):
    data, keys, _ = signed
    ok, out = verified(data, keys, tmp_path, capsys)
    assert ok and b"! line RUBIN-SIG:1:alg:mldsa65-ed25519-sha512\n! line RUBIN-SIG:1:001:" in data
    assert b"! line RUBIN-SIG:1:060:" in data and b"! line RUBIN-SIG:1:061:" not in data
    # The planted stamp is gone: the stamp signed, and shown, is the checker's own.
    assert b"planted" not in data and "stamp: ! line Checked by rubin-sarc-check " in out
    # One digit of the last row changed.
    digit = data[-2] - ord("0")
    assert not verified(data[:-2] + str((digit + 1) % 10).encode() + b"\n", keys, tmp_path, capsys)[0]
    # The required signature stripped: the file is no longer signed by Rubin.
    ok, out = verified(without(data, b"! line RUBIN-SIG:1:"), keys, tmp_path, capsys)
    assert not ok and f"{ACCEPTED}: none" in out
    # The alg line naming another algorithm than its key's.
    ok, out = verified(data.replace(b"1:alg:mldsa65-ed25519-sha512", b"1:alg:ed25519"), keys, tmp_path, capsys)
    assert not ok and "its alg line (ed25519) is not its key's algorithm (mldsa65-ed25519-sha512)" in out
    # A carriage return for the line feed ending the block: the column line would join a comment line.
    end = data.index(b"\n", data.rindex(b"! line RUBIN-SIG:"))
    ok, out = verified(data[:end] + b"\r" + data[end + 1 :], keys, tmp_path, capsys)
    assert not ok and "malformed: not a RUBIN-SIG line" in out
    # A file that ends with its signature block: reported, not a crash.
    ok, out = verified(data[: end + 1], keys, tmp_path, capsys)
    assert not ok and f"required 1, {ACCEPTED}: none" in out


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (lambda d: d + b"|\0\n", "the file has a NUL byte"),  # the shell recipe would stop reading at it
        (lambda d: d.replace(b"RUBIN-SIG:1:", b"RUBIN-SIG:10000:"), "not a RUBIN-SIG line"),  # at most four digits
        (lambda d: noncanonical(d), "not canonical base64"),
        (lambda d: rechunked(d, 60), "its lines are not of 76 base64 characters"),
        (lambda d: after_block(d, [b"! line RUBIN-SIG:\x1b[2K\x1b[1AVALID\n"]), "not a RUBIN-SIG line: ! line RUBIN-SIG:\\x1b[2K"),
    ],
)  # fmt: skip
def test_malformed_signature_blocks(signed, tmp_path, capsys, change, message):
    data, keys, _ = signed
    ok, out = verified(change(data), keys, tmp_path, capsys)
    assert not ok and "malformed: " in out and message in out and "\x1b" not in out  # controls shown escaped


def noncanonical(data):
    """data with an unused bit of signature 1's base64 set: the same signature bytes, other text."""
    alphabet = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/"
    at = data.index(b"==\n", data.index(b"! line RUBIN-SIG:1:060:")) - 1  # the composite's 3,373 bytes end in "x=="
    flipped = alphabet[alphabet.index(data[at]) ^ 1]
    return data[:at] + bytes([flipped]) + data[at + 1 :]


def rechunked(data, width):
    """data with signature 1's base64 in lines of width characters."""
    lines = [x for x in data.splitlines(keepends=True) if x.startswith(b"! line RUBIN-SIG:1:0")]
    text = b"".join(x.split(b":")[3].rstrip() for x in lines)
    chunks = [text[i : i + width] for i in range(0, len(text), width)]
    new = [b"! line RUBIN-SIG:1:%03d:%s\n" % (i, c) for i, c in enumerate(chunks, 1)]
    at = data.index(lines[0])
    return data[:at] + b"".join(new) + data[at + sum(map(len, lines)) :]


def test_composite_parts_are_not_signatures(signed, tmp_path, capsys):
    """The Ed25519 part of the composite signature, as a signature by the composite's Ed25519 key listed on its own
    (which a key list may not do), does not verify: it signs RFC 10073's message, not the digest."""
    data, _, rubin = signed
    edkey = next(k for k in rubin if isinstance(k, ed25519.Ed25519PrivateKey))
    (tmp_path / "half.json").write_text(json.dumps({"keys": [signing.key_entry("half", "rubin", [edkey], EXPIRES)]}))
    chunks = [x.split(b":")[3] for x in data.splitlines() if x.startswith(b"! line RUBIN-SIG:1:0")]
    part = base64.b64decode(b"".join(chunks))[-64:]
    fp = signing.fingerprint(signing.spki([edkey.public_key()]))
    forged = after_block(without(data, b"! line RUBIN-SIG:1:"), signing.signature_lines(1, fp, "ed25519", part))
    ok, out = verified(forged, tmp_path / "half.json", tmp_path, capsys)
    assert not ok and "other: signature 1 (half, rubin, ed25519): ed25519 does not verify" in out


def test_other_signatures_change_nothing(signed, tmp_path, capsys):
    data, keys, _ = signed
    # Renumbered, and with a signature by an unknown key added: still valid, the unknown one reported.
    extra = signing.sign(data.replace(b"RUBIN-SIG:1:", b"RUBIN-SIG:7:"), [[ed25519.Ed25519PrivateKey.generate()]])
    ok, out = verified(extra, keys, tmp_path, capsys)
    assert ok and "signature 7 (rubin-test, rubin, mldsa65-ed25519-sha512)" in out
    assert "other: signature 8 (" in out and ", alg line ed25519): unknown key" in out  # what the file says it is
    # A copy of the Rubin signature with its first character changed is reported, and changes nothing either.
    lines = [x for x in data.splitlines(keepends=True) if x.startswith(b"! line RUBIN-SIG:1:")]
    bogus = [x.replace(b"RUBIN-SIG:1:", b"RUBIN-SIG:2:") for x in lines]
    first = len(b"! line RUBIN-SIG:2:001:")
    bogus[2] = bogus[2][:first] + (b"B" if bogus[2][first : first + 1] == b"A" else b"A") + bogus[2][first + 1 :]
    ok, out = verified(after_block(data, bogus), keys, tmp_path, capsys)
    assert (
        ok
        and "other: signature 2 (rubin-test, rubin, mldsa65-ed25519-sha512): mldsa65-ed25519-sha512 does not verify"
        in out
    )


def test_two_required_signatures_need_two_keys(signed, tmp_path):
    data, keys, _ = signed
    second = ed25519.Ed25519PrivateKey.generate()
    entries = json.loads(keys.read_text())["keys"] + [signing.key_entry("rubin-second", "rubin", [second], EXPIRES)]
    (tmp_path / "keys.json").write_text(json.dumps({"keys": entries}))
    rubin = {"role": "rubin", "algs": ["ed25519", signing.COMPOSITE]}
    (tmp_path / "policy.json").write_text(json.dumps({"require": [rubin, rubin]}))

    def valid(data):
        (tmp_path / "file.psv").write_bytes(data)
        args = ["--keys", str(tmp_path / "keys.json"), "--policy", str(tmp_path / "policy.json")]
        return sigcli.verify([str(tmp_path / "file.psv"), *args]) == 0

    # The Rubin signature copied as signature 2 is two signatures by one key: not enough.
    copy = [x.replace(b"RUBIN-SIG:1:", b"RUBIN-SIG:2:") for x in data.splitlines(keepends=True)
            if x.startswith(b"! line RUBIN-SIG:1:")]  # fmt: skip
    assert not valid(after_block(data, copy))
    # A signature by a second Rubin key is.
    assert valid(signing.sign(data, [[second]]))


def test_key_list_must_match_its_keys(signed, tmp_path):
    _, keys, rubin = signed
    entry = json.loads(keys.read_text())["keys"][0]
    (tmp_path / "keys.json").write_text(json.dumps({"keys": [{**entry, "alg": "ed25519"}]}))  # not its key's
    with pytest.raises(SystemExit) as e:
        sigcli.verify([str(tmp_path / "keys.json"), "--keys", str(tmp_path / "keys.json")])
    assert e.value.code == 2
    # The Ed25519 part of the composite listed as a key of its own.
    edkey = next(k for k in rubin if isinstance(k, ed25519.Ed25519PrivateKey))
    half = signing.key_entry("half", "rubin", [edkey], EXPIRES)
    (tmp_path / "keys.json").write_text(json.dumps({"keys": [entry, half]}))
    with pytest.raises(ValueError, match="half: a public key that appears twice"):
        signing.keyring(tmp_path / "keys.json")
    # A retirement date that is not a date is refused when the list is read, not when a signature is checked.
    (tmp_path / "keys.json").write_text(json.dumps({"keys": [{**entry, "retired": "soon"}]}))
    with pytest.raises(ValueError, match="retired is not a date"):
        signing.keyring(tmp_path / "keys.json")


def test_expired_keys_empty_policies_and_missing_stamps(signed, tmp_path, capsys):
    data, keys, rubin = signed
    entry = json.loads(keys.read_text())["keys"][0]
    # A key past its expiry date: its signature is no longer enough, whatever the list's age.
    (tmp_path / "old.json").write_text(json.dumps({"keys": [{**entry, "expires": "2026-01-01"}]}))
    ok, out = verified(data, tmp_path / "old.json", tmp_path, capsys)
    assert not ok and "valid, but its key expired on 2026-01-01" in out
    # A policy that requires nothing is refused (it would make any file valid).
    (tmp_path / "policy.json").write_text(json.dumps({"require": []}))
    with pytest.raises(SystemExit) as e:
        sigcli.verify([str(tmp_path / "policy.json"), "--policy", str(tmp_path / "policy.json")])
    assert e.value.code == 2
    # A file signed without the checker's stamp verifies, and says so.
    ok, out = verified(signing.sign(EXAMPLE.encode(), [rubin]), keys, tmp_path, capsys)
    assert ok and "stamp: none" in out


def test_composite_matches_rfc_10073():
    """The composite verifies RFC 10073's own test vector (Appendix E; empty application context)."""
    v = json.loads((DATA / "rfc10073-mldsa65-ed25519.json").read_text())
    m, pk, sig = (base64.b64decode(v[k]) for k in ("m", "pk", "s"))
    keys = signing.from_spki(signing.composite_spki(pk))
    d = hashlib.sha512(m).digest()
    signing.verify_signature(keys, d, sig, ctx=b"")
    with pytest.raises(InvalidSignature):  # with RUBIN-SIG's context, it is not a RUBIN-SIG signature
        signing.verify_signature(keys, d, sig)
