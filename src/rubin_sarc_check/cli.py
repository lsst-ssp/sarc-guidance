"""rubin-sarc-check: check the linkages of an ADES PSV file against Rubin's SARC criteria (RULES.md)."""

import argparse
import csv
import math
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

from . import database, fileformat, known, psv, remote
from .check import Options, check
from .version import describe

REPORT = (
    "trkSub",
    "result",
    "branch",
    "failed",
    "nights",
    "tracklet_nights",
    "arc",
    "a",
    "e",
    "chi2dof",
    "rms",
    "support",
    "known",
)

# Options of a check run here, which --sign (the site's check, with the guidance's settings) does not take.
LOCAL_ONLY = (
    "for_review", "jobs", "cache_dir", "min_tracklet_sep", "min_tracklet_duration", "error_floor", "missing_error",
    "mag_floor", "any_obssubid", "rubin_submitter", "this_is_urgent", "known_objects", "skip_known_objects",
    "rubin_verify", "rubin_report",
)  # fmt: skip

MAX_JOBS = 32  # a polite default on shared machines


def default_jobs():
    return min(MAX_JOBS, available_cpus())


def available_cpus():
    """CPUs this process may use: its CPU affinity (which follows a cgroup cpuset, as under Slurm), capped by the
    cgroup v2 CPU quota (cpu.max) of its cgroup and every parent, as set in containers."""
    n = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else os.cpu_count()
    cgroup = Path("/proc/self/cgroup")
    if cgroup.exists():
        line = next((x for x in cgroup.read_text().splitlines() if x.startswith("0::")), None)  # cgroup v2
        d = Path("/sys/fs/cgroup" + line[3:]) if line else None
        while d is not None and d.is_relative_to("/sys/fs/cgroup"):
            limit = d / "cpu.max"
            if limit.exists():
                quota, period = limit.read_text().split()
                if quota != "max":
                    n = min(n, math.ceil(int(quota) / int(period)))
            d = d.parent if d != d.parent else None
    return n


def main(argv=None):
    p = argparse.ArgumentParser(prog="rubin-sarc-check", description=__doc__)
    p.add_argument("psv", help="ADES PSV file of X05 observations, one linkage per trkSub")
    p.add_argument("--report", help="write a per-linkage CSV report here")
    # Listed in --help but not in the README: submissions go to Rubin first, not straight to the MPC (MAINTAINING.md).
    p.add_argument(
        "--psv-out",
        help="write the rows to submit to the MPC here: passing non-TNO linkages; passing TNOs go to the same name "
        "with .tno before the extension, for the MPC's TNO queue",
    )
    p.add_argument(
        "--for-review",
        action="store_true",
        help="with --psv-out: write the files even if some linkages fail, with every linkage, for a SARC reviewer to approve",
    )
    p.add_argument(
        "--jobs",
        "-j",
        type=int,
        help=f"processes run in parallel (default: every CPU available to this process, at most {MAX_JOBS}; here {default_jobs()})",
    )
    p.add_argument(
        "--cache-dir",
        help="where the ephemeris data (~1.4 GB) and, with --known-objects local (the default), the MPC catalogue (~0.2 GB, daily) "
        "and its snapshots are kept (default: layup's own)",
    )
    p.add_argument(
        "--min-tracklet-sep",
        type=float,
        default=Options.min_tracklet_sep,
        help="arcsec between a night's first and last detection for a tracklet (default: %(default)s)",
    )
    p.add_argument(
        "--min-tracklet-duration",
        type=float,
        default=Options.min_tracklet_duration,
        help="minutes between a night's first and last detection for a tracklet (default: %(default)s)",
    )
    p.add_argument(
        "--error-floor",
        type=float,
        default=Options.error_floor,
        help="arcsec added in quadrature to rmsRA/rmsDec, in the fit and in --psv-out (default: %(default)s)",
    )
    p.add_argument(
        "--missing-error",
        type=float,
        help="arcsec: fit rows with a blank rmsRA/rmsDec with this weight (default: a blank is an error)",
    )
    p.add_argument(
        "--mag-floor",
        type=float,
        default=Options.mag_floor,
        help="mag added in quadrature to rmsMag in --psv-out (default: %(default)s)",
    )
    p.add_argument(
        "--any-obssubid",
        action="store_true",
        help="accept any LSST-<A>-<B>-<id> or X05-... obsSubID, not only the six Rubin data products",
    )
    p.add_argument(
        "--rubin-submitter",
        action="store_true",
        help="allow the submitter 'V. Rubin LSST' (Rubin's own program code), for checking Rubin's own batches",
    )
    p.add_argument(
        "--this-is-urgent",
        action="store_true",
        help="let linkages with alert-stream rows, and known objects, pass (send them only if they are urgent, "
        "and say why)",
    )
    objects = p.add_mutually_exclusive_group()
    objects.add_argument(
        "--known-objects",
        choices=known.CHOICES,
        default="local",
        help="how to check whether each linkage is a known object: local (from the MPC's catalogue, computed here) "
        "or jpl (sends JPL the times and positions of a few rows per linkage) (default: %(default)s)",
    )
    objects.add_argument(
        "--skip-known-objects",
        action="store_true",
        help="do not check for known objects (the rule known-object then passes)",
    )
    # Rubin staff only (MAINTAINING.md): checks that need Rubin's internal databases.
    p.add_argument(
        "--rubin-verify",
        action="store_true",
        help="Rubin staff only: also check every row against Rubin's databases (needs the [rubin] extra)",
    )
    p.add_argument("--rubin-report", help="with --rubin-verify: write every row that fails it here (CSV)")
    p.add_argument(
        "--sign",
        action="store_true",
        help="run the check on Rubin's submission site instead, which signs the files to submit if every linkage "
        "passes; writes them to --psv-out (default: next to the file, as NAME.signed.psv and NAME.signed.tno.psv). "
        "Needs a GitHub login: $GITHUB_TOKEN, $GH_TOKEN or the GitHub CLI's",
    )
    p.add_argument(
        "--service",
        default=os.environ.get("SARC_SERVICE", remote.SERVICE),
        help="with --sign: the submission site (default: $SARC_SERVICE, or %(default)s)",
    )
    p.add_argument("--version", action="version", version=describe())
    a = p.parse_args(argv)
    if a.sign:
        local = [f"--{k.replace('_', '-')}" for k in LOCAL_ONLY if getattr(a, k) != p.get_default(k)]
        if local:
            p.error(
                f"--sign runs the site's check, with the guidance's settings; {', '.join(local)} cannot be used with it"
            )
        return remote.sign(a.psv, a.report, a.psv_out, a.service)

    from layup.utilities.cache_location import default_cache_dir

    try:
        data = psv.read(a.psv)
    except ValueError as e:  # a file of several blocks
        print(f"rubin-sarc-check: {e}", file=sys.stderr)
        return 2
    opt = Options(
        min_tracklet_sep=a.min_tracklet_sep,
        min_tracklet_duration=a.min_tracklet_duration,
        error_floor=a.error_floor,
        mag_floor=a.mag_floor,
        missing_error=a.missing_error,
    )
    jobs = a.jobs or default_jobs()
    # The code and every setting that affects the result, at the top of every output.
    settings = (
        f"--error-floor {opt.error_floor} --mag-floor {opt.mag_floor} --min-tracklet-sep {opt.min_tracklet_sep} "
        f"--min-tracklet-duration {opt.min_tracklet_duration}"
        + (f" --missing-error {opt.missing_error}" if opt.missing_error is not None else "")
        + (" --any-obssubid" if a.any_obssubid else "")
        + (" --rubin-submitter" if a.rubin_submitter else "")
        + (" --this-is-urgent" if a.this_is_urgent else "")
        + (" --skip-known-objects" if a.skip_known_objects else f" --known-objects {a.known_objects}")
        + (" --rubin-verify" if a.rubin_verify else "")
        + (" --for-review" if a.for_review else "")
    )
    stamp = f"{describe()} on {datetime.now(UTC):%Y-%m-%dT%H:%M:%SZ} {settings}"
    print(f"{stamp} --jobs {jobs}")
    try:
        for w in fileformat.validate(data, a.any_obssubid, a.rubin_submitter):
            print(f"WARNING: {w}")
        mismatches = database.verify(data) if a.rubin_verify else None
        objects, catalogue = {}, None
        if not a.skip_known_objects:
            cache_dir = a.cache_dir or default_cache_dir()
            objects, catalogue = known.known(data, psv.mjd_utc(data.data.obsTime), a.known_objects, cache_dir, jobs)
        if catalogue:
            stamp += f" (MPC catalogue downloaded {catalogue})"
            print(f"Known objects: checked against the MPC's orbit catalogue as downloaded on {catalogue}")
        results = check(data, opt, a.cache_dir or default_cache_dir(), jobs)
    except ValueError as e:  # a format problem, or a blank error without --missing-error
        print(f"rubin-sarc-check: {e}", file=sys.stderr)
        return 2

    if mismatches is not None:
        rubin_verification(data, mismatches, results, a.rubin_report, stamp)
    urgent_rules(data, objects, results, a.this_is_urgent)
    for r in results:
        if not r.passed:
            why = (f"{k} ({r.info['known']})" if k == "known-object" else k for k, v in r.rules.items() if not v)
            print(f"FAIL {r.trkSub}: {' '.join(why)}")
    passed = [r for r in results if r.passed]
    print(f"{len(results)} linkage(s): {len(passed)} pass, {len(results) - len(passed)} fail")
    if a.report:
        with open(a.report, "w", newline="") as f:
            f.write(f"# {stamp}\n")
            w = csv.DictWriter(f, REPORT)
            w.writeheader()
            for r in results:
                w.writerow(
                    {
                        "trkSub": r.trkSub,
                        "result": "pass" if r.passed else "fail",
                        "branch": "tno" if r.tno else "asteroid",
                        "failed": " ".join(k for k, v in r.rules.items() if not v),
                    }
                    | r.info
                )
    if a.psv_out and len(passed) < len(results) and not a.for_review:  # all or nothing
        print(f"{a.psv_out}: not written, as {len(results) - len(passed)} linkage(s) fail")
    elif a.psv_out:
        out = Path(a.psv_out)
        parts = (
            (out, False, "non-TNO linkages"),
            (out.with_name(f"{out.stem}.tno{out.suffix}"), True, "TNO linkages (a >= 30 au, or unbound at >= 30 au)"),
        )
        written = results if a.for_review else passed
        for path, tno, what in parts:
            chosen = [r for r in written if r.tno == tno and len(r.rows)]
            if not chosen:  # an ADES file with no data rows is rejected: none is written
                print(f"{path}: no {'' if a.for_review else 'passing '}{what}; not written")
                continue
            failing = sum(not r.passed for r in chosen)
            if failing:
                what += f", {failing} of them failing (for review)"
            rows = [i for r in chosen for i in r.rows]
            psv.write(path, data, rows, opt.error_floor, opt.mag_floor, [f"Checked by {stamp}", f"this file: {what}"])
            print(f"{path}: {len(chosen)} {what}, {len(rows)} rows")
    return 0 if len(passed) == len(results) else 1


def urgent_rules(data, objects, results, urgent):
    """The rules `alert-stream` and `known-object`: linkages with an alert-stream row, and known objects (objects:
    {trkSub: designation}), pass only with --this-is-urgent."""
    alert = {t for t, x in zip(data.data.trkSub, data.data.obsSubID, strict=True) if x.startswith("LSST-AP-")}
    for r in results:
        r.rules["alert-stream"] = urgent or r.trkSub not in alert
        r.rules["known-object"] = urgent or r.trkSub not in objects
        if r.trkSub in objects:
            r.info["known"] = objects[r.trkSub]


def rubin_verification(data, mismatches, results, path, stamp):
    """Fail the rule `database` of every linkage with a row in mismatches; say what disagreed, and write each row
    that did to path (if given)."""
    trk = data.data.trkSub
    bad = {trk[i] for i, *_ in mismatches}
    for r in results:
        r.rules["database"] = r.trkSub not in bad
    fields = {}
    for _, field, *_ in mismatches:
        fields[field] = fields.get(field, 0) + 1
    rows = len({i for i, *_ in mismatches})
    print(
        f"Rubin verification: {rows} row(s) of {len(bad)} linkage(s) fail"
        + "".join(f"; {f}: {n}" for f, n in fields.items())
    )
    if path:
        with open(path, "w", newline="") as f:
            f.write(f"# {stamp}\n")
            w = csv.writer(f)
            w.writerow(("trkSub", "obsSubID", "field", "psv"))  # never the database's value: submitters see this
            w.writerows((trk[i], data.data.obsSubID[i], field, value) for i, field, value, _ in mismatches)


if __name__ == "__main__":
    sys.exit(main())
