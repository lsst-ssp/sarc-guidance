"""--sign end to end, against a stand-in for the submission site that answers as its API does."""

import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from rubin_sarc_check import cli, remote

EXAMPLE = Path(__file__).parent / "data" / "example.psv"
TOKEN = "github-token"


class Site(ThreadingHTTPServer):
    """A job that is queued, runs, then ends as `end` (a job's JSON, as the site's GET /api/jobs/ID gives it)."""

    def __init__(self, end):
        super().__init__(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server_address[1]}/site"
        self.states = [{"state": "queued", "queue_position": 2}, {"state": "running"}, end]
        self.uploaded = None


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        assert self.headers["Authorization"] == f"Bearer {TOKEN}"
        self.server.uploaded = self.rfile.read(int(self.headers["Content-Length"]))
        self.job(self.server.states[0])

    def do_GET(self):
        assert self.headers["Authorization"] == f"Bearer {TOKEN}"
        if self.path.startswith("/site/jobs/J/files/"):
            return self.send(f"contents of {self.path.rsplit('/', 1)[1]}".encode(), "text/plain")
        self.job(self.server.states.pop(0) if len(self.server.states) > 1 else self.server.states[0])

    def job(self, j):
        defaults = {"id": "J", "url": "https://site/jobs/J", "message": "", "queue_position": None,
                    "progress": None, "files": [], "failures": []}  # fmt: skip
        self.send(json.dumps(defaults | j).encode(), "application/json")

    def send(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def site(request, monkeypatch):
    monkeypatch.setattr(remote, "POLL", 0)
    monkeypatch.setenv("GITHUB_TOKEN", TOKEN)
    s = Site(request.param)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()


def files(*names):
    return [{"name": n, "url": f"/site/jobs/J/files/{n}"} for n in names]


PASSED = {"state": "passed", "message": "All 2 linkages pass; the files to submit are signed.",
          "files": files("submit.psv", "submit.tno.psv", "report.csv"),
          "next_steps": "1. Submit each signed file", "ticket": "Summary: X05 SARC submission"}  # fmt: skip
FAILED = {"state": "failed", "message": "1 of 2 linkages fail; nothing was signed.", "files": files("report.csv"),
          "failures": [{"trkSub": "AA00002", "failed": ["tracklets", "chi2"]}]}  # fmt: skip


@pytest.mark.parametrize("site", [PASSED], indirect=True)
def test_sign_writes_both_signed_files_and_the_report(site, tmp_path, capsys):
    psv = tmp_path / "linkages.psv"
    psv.write_bytes(EXAMPLE.read_bytes())
    assert cli.main([str(psv), "--sign", "--service", site.url, "--report", str(tmp_path / "r.csv")]) == 0
    assert EXAMPLE.read_bytes() in site.uploaded
    assert (tmp_path / "linkages.signed.psv").read_text() == "contents of submit.psv"
    assert (tmp_path / "linkages.signed.tno.psv").read_text() == "contents of submit.tno.psv"
    assert (tmp_path / "r.csv").read_text() == "contents of report.csv"
    out = capsys.readouterr().out
    assert "queued, position 2" in out and "linkages.signed.tno.psv: signed TNOs" in out
    assert out.rstrip().endswith("1. Submit each signed file")  # the site's current steps, not the package's
    assert (tmp_path / "linkages.ticket.txt").read_text() == "Summary: X05 SARC submission"


@pytest.mark.parametrize("site", [FAILED], indirect=True)
def test_sign_failing_linkages_signs_nothing_and_says_how_to_ask_for_review(site, tmp_path, capsys):
    assert cli.main([str(EXAMPLE), "--sign", "--service", site.url, "--psv-out", str(tmp_path / "out.psv")]) == 1
    out = capsys.readouterr().out
    assert "FAIL AA00002: tracklets chi2" in out and "request a review on the file's page: https://site/jobs/J" in out
    assert not list(tmp_path.iterdir())


def test_sign_without_a_login_says_how_to_get_one(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GH_TOKEN", raising=False)
    gh = tmp_path / "gh"  # installed, but not logged in
    gh.write_text("#!/bin/sh\necho 'no oauth token found for github.com' >&2\nexit 1\n")
    gh.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:{os.environ['PATH']}")
    assert cli.main([str(EXAMPLE), "--sign"]) == remote.NO_LOGIN
    err = capsys.readouterr().err
    assert "gh auth login" in err and "export GITHUB_TOKEN=" in err and remote.SERVICE in err


def test_sign_refuses_settings_of_a_local_check(capsys):
    with pytest.raises(SystemExit):
        cli.main([str(EXAMPLE), "--sign", "--error-floor", "0"])
    assert "--error-floor cannot be used with it" in capsys.readouterr().err


def test_the_guidance_page_says_what_the_package_says():
    """The site serves the package's text for agents (/llms.txt); the guidance page carries the same."""
    page = (Path(__file__).parents[1] / "index.md").read_text()
    for name in ("mpc.md", "agents.md"):
        assert (Path(remote.__file__).parent / name).read_text() in page
