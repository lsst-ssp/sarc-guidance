"""Rubin's signatures (SIGNING.md): the X-ADES-SIG format of ades-sign, with Rubin's key list, policy and stamp."""

from pathlib import Path

import ades_sign

KEYS = Path(__file__).with_name("keys.json")  # Rubin's key list, bundled with the checker
POLICY = {"require": [{"role": "rubin", "algs": ["ed25519", ades_sign.COMPOSITE, "ml-dsa-65"]}]}
STAMP = b"! line Checked by "  # the first line of the checker's stamp


def verify(data, keys, policy=POLICY):
    """(valid, report lines) of a PSV file's bytes, as ades_sign.verify, with the checker's stamp first."""
    valid, report = ades_sign.verify(data, keys, policy)
    try:
        lines, block, _ = ades_sign.parse(data)
    except ades_sign.Malformed:
        return valid, report
    found = [f"stamp: {ades_sign.printable(x.decode(errors='backslashreplace').rstrip())}" for x in stamp(lines, block)]
    return valid, (found or ["stamp: none (no 'Checked by' line just before the signature block)"]) + report


def stamp(lines, block):
    """The stamp: the lines from the last "Checked by" line of the first "# comment" block to the signature
    block."""
    if block is None:
        return []
    start = next((i for i in range(block.start - 1, -1, -1) if lines[i].startswith(STAMP)), None)
    head = lines[start : block.start] if start is not None else []
    return head if all(x.startswith(b"!") for x in head) else []
