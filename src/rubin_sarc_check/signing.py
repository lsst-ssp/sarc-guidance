"""Rubin's signatures (SIGNING.md): the X-ADES-SIG format of ades-sign, with Rubin's key list, policy and stamp."""

from pathlib import Path

import ades_sign

KEYS = Path(__file__).with_name("keys.json")  # Rubin's key list, bundled with the checker
POLICY = {"require": [{"role": "rubin", "algs": ["ed25519", ades_sign.COMPOSITE, "ml-dsa-65"]}]}
STAMP = "! line Checked by "  # the first line of the checker's stamp


def report(result):
    """The report of a Verification (ades_sign.verify), with the checker's stamp first."""
    if result.error:
        return result.report()
    found = [f"stamp: {ades_sign.printable(x)}" for x in stamp(result)]
    return (found or ["stamp: none (no 'Checked by' line just before the signature block)"]) + result.report()


def stamp(result):
    """The checker's stamp in a Verification: its comment lines from the last "Checked by" line on (they end at the
    signature block)."""
    starts = [i for i, x in enumerate(result.comments) if x.startswith(STAMP)]
    return list(result.comments[starts[-1] :]) if starts else []
