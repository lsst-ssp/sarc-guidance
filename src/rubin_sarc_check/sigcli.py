"""Command lines for RUBIN-SIG signatures (SIGNING.md): rubin-sarc-verify and rubin-sarc-key."""

import argparse
import datetime
import json
import sys
from pathlib import Path

from . import signing

LIFETIME = datetime.timedelta(days=730)  # a new key expires two years after it is made, by default


def verify(argv=None):
    """rubin-sarc-verify: check the RUBIN-SIG signatures of ADES PSV files."""
    p = argparse.ArgumentParser(prog="rubin-sarc-verify", description=verify.__doc__)
    p.add_argument("psv", nargs="+", help="signed ADES PSV files")
    p.add_argument("--keys", default=signing.KEYS, help="the key list (default: the one bundled with the checker)")
    p.add_argument("--policy", help="a JSON file naming the signatures required (default: a current Rubin key)")
    a = p.parse_args(argv)
    try:
        keys = signing.keyring(a.keys)
        policy = signing.load_policy(a.policy) if a.policy else signing.POLICY
    except ValueError as e:
        p.error(str(e))
    ok = True
    for path in a.psv:
        valid, report = signing.verify(Path(path).read_bytes(), keys, policy)
        ok &= valid
        print(f"{signing.printable(path)}: {'VALID' if valid else 'INVALID'}")
        for line in report:
            print(f"  {line}")
    return 0 if ok else 1


def key(argv=None):
    """rubin-sarc-key: make a new signing key and print its entry for the key list (keys.json)."""
    p = argparse.ArgumentParser(prog="rubin-sarc-key", description=key.__doc__)
    p.add_argument("name", help="the key's name in the key list, e.g. rubin-2026a")
    p.add_argument("alg", choices=list(signing.ALGS), help="its algorithm")
    p.add_argument("out", help="write the private key here (a new file; encrypted if RUBIN_SIG_PASSPHRASE is set)")
    p.add_argument("--role", default="rubin", help="its role in the key list (default: %(default)s)")
    expires = (datetime.datetime.now(datetime.UTC).date() + LIFETIME).isoformat()
    p.add_argument("--expires", default=expires, help="the date it expires, YYYY-MM-DD (default: in two years)")
    a = p.parse_args(argv)
    if not signing.iso_date(a.expires):
        p.error(f"--expires {a.expires}: not a date (YYYY-MM-DD)")
    password = signing.passphrase()
    if password is None:
        print(f"rubin-sarc-key: WARNING: {a.out} is not encrypted (RUBIN_SIG_PASSPHRASE is not set)", file=sys.stderr)
    private = signing.new_key(a.alg, a.out, password)
    print(json.dumps(signing.key_entry(a.name, a.role, private, a.expires), indent=2))
    public = [k.public_key() for k in signing.ordered(private)]
    print(f"fingerprint: {signing.fingerprint(signing.spki(public))}", file=sys.stderr)
    return 0
