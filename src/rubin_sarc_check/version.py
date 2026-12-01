"""The version and commit of the code that is running, for every run's output."""

import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # the repository, when running from a checkout (an editable install)


def provenance():
    """(version, commit, modified): from git when running from a checkout, else as recorded when it was built."""
    if (ROOT / ".git").exists():

        def git(*args):
            return subprocess.run(
                ["git", "-C", str(ROOT), *args], capture_output=True, text=True, check=True
            ).stdout.strip()

        version = git("describe", "--tags", "--match", "v[0-9]*.[0-9]*.[0-9]*", "--dirty")
        return version, git("rev-parse", "HEAD"), version.endswith("-dirty")
    from ._version import commit, modified, version

    return version, commit, modified


def describe():
    version, commit, modified = provenance()
    return f"rubin-sarc-check {version} (commit {commit}{', with uncommitted changes' if modified else ''})"
