"""--sign: the same check, run by Rubin's submission site, which signs the files to submit if every linkage passes.
Python's standard library only: the site does the work."""

import json
import os
import subprocess
import sys
import time
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import Request, urlopen

SERVICE = "https://usdf-rsp-dev.slac.stanford.edu/verify-discovery"
POLL = 5  # seconds between looks at a job
SIGNED = {"passed", "approved"}
ENDED = SIGNED | {"failed", "over-limit", "error", "cancelled"}
# Exit codes (README.md): 0 signed; 1 linkages fail; 2 the file was not checked; 3 no login; 4 try again later.
FAIL, NOT_CHECKED, NO_LOGIN, LATER = 1, 2, 3, 4

NO_TOKEN = """No GitHub login found. The site uses one only to learn your GitHub username. Do one of these, then run
the command again:
  - With the GitHub CLI (https://cli.github.com): run `gh auth login`.
  - Without it: create a token at https://github.com/settings/personal-access-tokens/new (give it no
    permissions: it then can't read or change anything), and run `export GITHUB_TOKEN=<the token>`.
  - Or upload the file on the web page instead: {service}/"""


class Failed(Exception):
    """The site refused, or could not be reached; args: the exit code, and what to tell the user."""


def token():
    """A GitHub token: $GITHUB_TOKEN, $GH_TOKEN, or the GitHub CLI's; None if there is none."""
    for name in ("GITHUB_TOKEN", "GH_TOKEN"):
        if os.environ.get(name, "").strip():
            return os.environ[name].strip()
    try:
        gh = subprocess.run(["gh", "auth", "token"], check=False, capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):  # not installed
        return None
    return gh.stdout.strip() if gh.returncode == 0 and gh.stdout.strip() else None


def sign(psv, report, psv_out, service):
    """Upload psv to the site, wait for its check, and write the signed files (and report, if given); the exit code."""
    service = service.rstrip("/")
    tok = token()
    if tok is None:
        print(NO_TOKEN.format(service=service), file=sys.stderr)
        return NO_LOGIN
    try:
        job = upload(service, tok, Path(psv))
        print(f"Uploaded {psv}: {job['url']}")
        job = wait(service, tok, job)
        return outcome(service, tok, job, Path(psv), report, psv_out)
    except Failed as e:
        print(f"rubin-sarc-check: {e.args[1]}", file=sys.stderr)
        return e.args[0]


def outcome(service, tok, job, psv, report, psv_out):
    """Say how the job ended, write its files, and return the exit code."""
    print(job["message"])
    if report and any(f["name"] == "report.csv" for f in job["files"]):
        download(service, tok, job, "report.csv", Path(report))
        print(f"{report}: the report")
    for f in job["failures"]:
        print(f"FAIL {f['trkSub']}: {' '.join(f['failed'])}")
    if job["state"] in SIGNED:
        for name, path, what in outputs(psv, psv_out):
            if any(f["name"] == name for f in job["files"]):
                download(service, tok, job, name, path)
                print(f"{path}: {what}")
        ticket = outputs(psv, psv_out)[0][1]
        ticket = ticket.with_name(f"{ticket.name.removesuffix('.psv').removesuffix('.signed')}.ticket.txt")
        ticket.write_text(job["ticket"])
        print(f"{ticket}: the MPC ticket's text, ready to paste")
        print(
            "The signed files are the subset the MPC takes now (without the single nights of linkages that are not "
            "TNOs): keep your original file.\n"
        )
        print(job["next_steps"])
        return 0
    if job["state"] == "failed":
        print(f"To ask for an exception, request a review on the file's page: {job['url']}")
        return FAIL
    return LATER if job["state"] in ("over-limit", "cancelled") else NOT_CHECKED


def outputs(psv, psv_out):
    """(the site's name, where to write it, what it is) of each signed file."""
    out = Path(psv_out) if psv_out else psv.with_name(f"{psv.stem}.signed.psv")
    tno = out.with_name(f"{out.stem}.tno{out.suffix}")
    return (
        ("submit.psv", out, "signed, to submit to the MPC"),
        ("submit.tno.psv", tno, "signed TNOs, to submit to the MPC separately, as a file of its own"),
    )


def wait(service, tok, job):
    """Poll the job until it ends, saying where it is when that changes; the ended job."""
    said = None
    while job["state"] not in ENDED:
        time.sleep(POLL)
        job = call(service, tok, "GET", f"/api/jobs/{job['id']}")
        p = job["progress"] or {}
        now = (
            f"queued, position {job['queue_position']}"
            if job["state"] == "queued"
            else f"running: {p['step']}, {p['percent']}%"
            if p
            else job["state"]
        )
        if now != said:
            print(now, flush=True)
            said = now
    return job


def upload(service, tok, psv):
    """POST the file to /api/jobs; the queued job."""
    boundary = uuid.uuid4().hex
    body = (
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="{psv.name}"\r\n'
        "Content-Type: text/plain\r\n\r\n".encode()
        + psv.read_bytes()
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return call(service, tok, "POST", "/api/jobs", body, f"multipart/form-data; boundary={boundary}")


def download(service, tok, job, name, path):
    url = next(f["url"] for f in job["files"] if f["name"] == name)
    path.write_bytes(fetch(Request(urljoin(service + "/", url), headers=auth(tok))))


def call(service, tok, method, path, body=None, content_type=None):
    """A JSON API call."""
    headers = auth(tok) | {"Accept": "application/json"} | ({"Content-Type": content_type} if content_type else {})
    return json.loads(fetch(Request(service + path, body, headers, method=method)))


def auth(tok):
    return {"Authorization": f"Bearer {tok}", "User-Agent": "rubin-sarc-check"}


def fetch(request):
    """The response's body; Failed with the exit code and the site's reason if it refuses or can't be reached."""
    try:
        with urlopen(request, timeout=120) as r:
            return r.read()
    except HTTPError as e:
        try:
            detail = json.loads(e.read())["detail"]
        except (ValueError, KeyError, TypeError):
            detail = f"{e.code} {e.reason}"
        if e.code == 401:
            raise Failed(NO_LOGIN, f"GitHub did not accept the token ({detail}). Make a new one, or log in again "
                         "with `gh auth login`.") from None  # fmt: skip
        if e.code == 429:
            when = e.headers.get("Retry-After")
            raise Failed(LATER, detail + (f" Try again in {int(when) // 60 + 1} minutes." if when else "")) from None
        raise Failed(LATER if e.code >= 500 else NOT_CHECKED, detail) from None
    except (URLError, TimeoutError) as e:
        raise Failed(LATER, f"could not reach {request.full_url}: {getattr(e, 'reason', e)}") from None
