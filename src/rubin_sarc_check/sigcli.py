"""rubin-sarc-verify: check that ADES PSV files are signed by Rubin (SIGNING.md)."""

import argparse
from pathlib import Path

import ades_sign

from . import signing


def verify(argv=None):
    """rubin-sarc-verify: check that ADES PSV files are signed by Rubin, and show the checker's stamp."""
    p = argparse.ArgumentParser(prog="rubin-sarc-verify", description=verify.__doc__)
    p.add_argument("psv", nargs="+", help="signed ADES PSV files")
    p.add_argument("--keylist", default=signing.KEYS, help="the key list (default: Rubin's, bundled with the checker)")
    p.add_argument("--policy", help="a JSON file naming the signatures required (default: a current Rubin key)")
    a = p.parse_args(argv)
    try:
        keylist = ades_sign.load_keylist(a.keylist)
        policy = ades_sign.load_policy(a.policy) if a.policy else signing.POLICY
    except ValueError as e:
        p.error(str(e))
    ok = True
    for path in a.psv:
        result = ades_sign.verify(Path(path).read_bytes(), keylist, policy)
        ok &= result.valid
        print(f"{ades_sign.printable(path)}: {'VALID' if result.valid else 'INVALID'}")
        for line in signing.report(result):
            print(f"  {line}")
    return 0 if ok else 1
