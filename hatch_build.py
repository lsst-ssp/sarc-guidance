"""Build hook: record the version, the commit id and whether the tree was modified (see pyproject.toml)."""

import subprocess
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

VERSION_FILE = "src/rubin_sarc_check/_version.py"


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        def git(*args):
            return subprocess.run(
                ["git", *args], cwd=self.root, capture_output=True, text=True, check=True
            ).stdout.strip()

        modified = git("status", "--porcelain", "--untracked-files=no") != ""
        (Path(self.root) / VERSION_FILE).write_text(
            f'version = "{self.metadata.version}"\ncommit = "{git("rev-parse", "HEAD")}"\nmodified = {modified}\n'
        )
        build_data["artifacts"].append(VERSION_FILE)  # git-ignored, so not included otherwise
