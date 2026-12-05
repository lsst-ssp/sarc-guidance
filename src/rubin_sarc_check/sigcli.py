"""rubin-sarc-verify: check that ADES PSV files are signed by Rubin (SIGNING.md)."""

import argparse
from pathlib import Path

import ades_sign

from . import signing


def verify(argv=None):
    """rubin-sarc-verify: check that ADES PSV files are signed by Rubin, and show the checker's stamp."""
    p = argparse.ArgumentParser(prog="rubin-sarc-verify", description=verify.__doc__)
    p.add_argument("psv", nargs="+", help="signed ADES PSV files")
    p.add_argument("--keys", default=signing.KEYS, help="the key list (default: Rubin's, bundled with the checker)")
    p.add_argument("--policy", help="a JSON file naming the signatures required (default: a current Rubin key)")
    a = p.parse_args(argv)
    try:
        keys = ades_sign.keyring(a.keys)
        policy = ades_sign.load_policy(a.policy) if a.policy else signing.POLICY
    except ValueError as e:
        p.error(str(e))
    ok = True
    for path in a.psv:
        valid, report = signing.verify(Path(path).read_bytes(), keys, policy)
        ok &= valid
        print(f"{ades_sign.printable(path)}: {'VALID' if valid else 'INVALID'}")
        for line in report:
            print(f"  {line}")
    return 0 if ok else 1
