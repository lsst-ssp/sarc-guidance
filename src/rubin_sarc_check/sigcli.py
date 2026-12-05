"""Command lines for RUBIN-SIG signatures (SIGNING.md): rubin-sarc-verify and rubin-sarc-key."""

import argparse
import json
import sys
from pathlib import Path

from . import signing


def verify(argv=None):
    """rubin-sarc-verify: check the RUBIN-SIG signatures of ADES PSV files."""
    p = argparse.ArgumentParser(prog="rubin-sarc-verify", description=verify.__doc__)
    p.add_argument("psv", nargs="+", help="signed ADES PSV files")
    p.add_argument("--keys", default=signing.KEYS, help="the key list (default: the one bundled with the checker)")
    p.add_argument("--policy", help="a JSON file naming the signatures required (default: a current Rubin key)")
    a = p.parse_args(argv)
    try:
        keys = signing.keyring(a.keys)
    except ValueError as e:
        p.error(str(e))
    policy = json.loads(Path(a.policy).read_text()) if a.policy else signing.POLICY
    ok = True
    for path in a.psv:
        valid, report = signing.verify(Path(path).read_bytes(), keys, policy)
        ok &= valid
        print(f"{path}: {'VALID' if valid else 'INVALID'}")
        for line in report:
            print(f"  {line}")
    return 0 if ok else 1


def key(argv=None):
    """rubin-sarc-key: make a new signing key and print its entry for the key list (keys.json)."""
    p = argparse.ArgumentParser(prog="rubin-sarc-key", description=key.__doc__)
    p.add_argument("name", help="the key's name in the key list, e.g. rubin-2026a")
    p.add_argument("algs", choices=["ed25519", "ml-dsa-65", "ed25519+ml-dsa-65"], help="its algorithm(s)")
    p.add_argument("out", help="write the private key here (a new file; encrypted if RUBIN_SIG_PASSPHRASE is set)")
    p.add_argument("--role", default="rubin", help="its role in the key list (default: %(default)s)")
    a = p.parse_args(argv)
    password = signing.passphrase()
    if password is None:
        print(f"rubin-sarc-key: WARNING: {a.out} is not encrypted (RUBIN_SIG_PASSPHRASE is not set)", file=sys.stderr)
    private = signing.new_key(a.algs, a.out, password)
    print(json.dumps(signing.key_entry(a.name, a.role, private), indent=2))
    public = sorted((k.public_key() for k in private), key=signing.order)
    print(f"fingerprint: {signing.fingerprint(public)}", file=sys.stderr)
    return 0
