"""RUBIN-SIG: signatures embedded in the "# comment" block of an ADES PSV file (SIGNING.md)."""

import base64
import datetime
import hashlib
import json
import os
import re
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa

PREFIX = b"! line RUBIN-SIG:"
CHUNK = 72  # base64 characters per line
ALGS = {  # name: (private key class, public key class), in the order a composite's parts are written
    "ed25519": (ed25519.Ed25519PrivateKey, ed25519.Ed25519PublicKey),
    "ml-dsa-65": (mldsa.MLDSA65PrivateKey, mldsa.MLDSA65PublicKey),
}
KEYS = Path(__file__).with_name("keys.json")  # the key list bundled with the checker
POLICY = {"require": [{"role": "rubin", "algs": ["ed25519", "ed25519+ml-dsa-65", "ml-dsa-65"]}]}
PASSPHRASE = "RUBIN_SIG_PASSPHRASE"  # environment variable: the passphrase of encrypted private keys
LINE = re.compile(rb"([1-9][0-9]*):(?:key:([0-9a-f]{64})|([a-z0-9-]+):([0-9]{3}):([A-Za-z0-9+/=]{1,72}))")


class Malformed(ValueError):
    pass


# Signing


def sign(data, keys):
    """data (a PSV file's bytes) with a signature added by each of keys (each a list of private keys, two for a
    composite) at the end of its "# comment" block."""
    lines, block, sigs = parse(data)
    msg = message(data)
    new = [] if block else [PREFIX + b"v1\n"]
    n = max(sigs, default=0)
    for key in keys:
        n += 1
        key = sorted(key, key=order)
        new.append(PREFIX + b"%d:key:%s\n" % (n, fingerprint([k.public_key() for k in key]).encode()))
        for k in key:
            text = base64.b64encode(k.sign(msg))
            chunks = [text[i : i + CHUNK] for i in range(0, len(text), CHUNK)]
            new += [PREFIX + b"%d:%s:%03d:%s\n" % (n, alg(k).encode(), i, c) for i, c in enumerate(chunks, 1)]
    at = block.stop if block else comment_end(lines)
    return b"".join(lines[:at] + new + lines[at:])


def load_private(path):
    """The private keys in a PEM file: one, or two for a composite key."""
    password = os.environ.get(PASSPHRASE)
    return [serialization.load_pem_private_key(b, password and password.encode()) for b in pem_blocks(path)]


def new_key(algs, path):
    """Write a new private key (algs: e.g. "ed25519+ml-dsa-65") to path, readable by its owner only, encrypted if
    RUBIN_SIG_PASSPHRASE is set; return its private keys."""
    keys = [ALGS[a][0].generate() for a in algs.split("+")]
    password = os.environ.get(PASSPHRASE)
    crypt = serialization.BestAvailableEncryption(password.encode()) if password else serialization.NoEncryption()
    pem = b"".join(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, crypt) for k in keys)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(pem)
    return keys


def key_entry(name, role, keys):
    """The key list's entry for a key (its private keys)."""
    public = [k.public_key() for k in sorted(keys, key=order)]
    pem = (k.public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo) for k in public)
    return {"name": name, "role": role, "algs": [alg(k) for k in public], "public": [p.decode() for p in pem],
            "retired": None}  # fmt: skip


# Verification


def verify(data, registry, policy=POLICY, today=None):
    """(valid, report lines) of a PSV file's bytes, against a key list (keys.json's contents) and a policy."""
    try:
        _, _, sigs = parse(data)
    except Malformed as e:
        return False, [f"malformed: {e}"]
    today = today or datetime.date.today()
    keys = {fingerprint(load_public(e["public"])): e for e in registry["keys"]}
    msg = message(data)
    status = {n: check(msg, groups, keys.get(fp), today) for n, (fp, groups) in sigs.items()}
    report, used = [], set()
    for i, r in enumerate(policy["require"], 1):
        want = f"required {i}, a current {r['role']} key ({', '.join(r['algs'])}):"
        met = [
            n
            for n, (fp, _) in sorted(sigs.items())
            if status[n] == "valid" and keys[fp]["role"] == r["role"] and algs(keys[fp]) in r["algs"]
        ]
        used.update(met[:1])
        report.append(f"{want} signature {met[0]} ({describe(keys[sigs[met[0]][0]])})" if met else f"{want} none")
    for n, (fp, _) in sorted(sigs.items()):
        if n not in used:
            report.append(f"other: signature {n} ({describe(keys[fp]) if fp in keys else fp}): {status[n]}")
    return len(used) == len(policy["require"]), report


def check(msg, groups, entry, today):
    """A signature's status: valid, or why not."""
    if entry is None:
        return "unknown key"
    if sorted(groups) != sorted(entry["algs"]):
        return f"its parts ({'+'.join(sorted(groups, key=list(ALGS).index))}) are not its key's ({algs(entry)})"
    for key in load_public(entry["public"]):
        try:
            key.verify(base64.b64decode(groups[alg(key)], validate=True), msg)
        except (InvalidSignature, ValueError):
            return f"{alg(key)} does not verify"
    if entry["retired"] is not None and datetime.date.fromisoformat(entry["retired"]) <= today:
        return f"valid, but its key was retired on {entry['retired']}"
    return "valid"


def describe(entry):
    return f"{entry['name']}, {entry['role']}, {algs(entry)}"


def algs(entry):
    """A key's algorithms as the policy names them, e.g. "ed25519+ml-dsa-65"."""
    return "+".join(sorted(entry["algs"], key=list(ALGS).index))


def load_registry(path=KEYS):
    return json.loads(Path(path).read_text())


def load_public(pems):
    return [serialization.load_pem_public_key(p.encode()) for p in pems]


# The format


def message(data):
    """The signed message: data without its RUBIN-SIG lines."""
    return b"".join(x for x in data.splitlines(keepends=True) if not x.startswith(PREFIX))


def parse(data):
    """(lines, the slice of lines holding the RUBIN-SIG block or None, {n: (fingerprint, {alg: base64})})."""
    if not data.endswith(b"\n"):
        raise Malformed("the file does not end with a line ending")
    lines = data.splitlines(keepends=True)
    at = [i for i, x in enumerate(lines) if x.startswith(PREFIX)]
    if not at:
        return lines, None, {}
    block = slice(at[0], at[-1] + 1)
    if at != list(range(block.start, block.stop)):
        raise Malformed("the RUBIN-SIG lines are not one block")
    if block.stop != comment_end(lines) or lines[block.start].rstrip(b"\r\n") != PREFIX + b"v1":
        raise Malformed(
            "the RUBIN-SIG block does not start with RUBIN-SIG:v1 at the end of the first '# comment' block"
        )
    sigs, last = {}, None
    for x in lines[block.start + 1 : block.stop]:
        m = LINE.fullmatch(x[len(PREFIX) :].rstrip(b"\r\n"))
        if not m:
            raise Malformed(f"not a RUBIN-SIG line: {x.decode(errors='replace').strip()}")
        n, fp, name, k, chunk = int(m[1]), m[2], m[3], m[4], m[5]
        if fp:
            if n in sigs:
                raise Malformed(f"signature {n} appears twice")
            sigs[n], last = (fp.decode(), {}), n
            continue
        groups = sigs[last][1] if n == last else None
        name = name.decode()
        if groups is None or (name in groups and list(groups)[-1] != name):
            raise Malformed(f"signature {n}: a line out of place")
        groups.setdefault(name, []).append(chunk)
        if int(k) != len(groups[name]):
            raise Malformed(f"signature {n}: {name} lines out of order")
    if any(not groups for _, groups in sigs.values()):
        raise Malformed("a signature has a key line but no signature lines")
    return lines, block, {n: (fp, {a: b"".join(c) for a, c in g.items()}) for n, (fp, g) in sigs.items()}


def comment_end(lines):
    """The index of the line after the file's first "# comment" block."""
    start = next((i for i, x in enumerate(lines) if x.split() == [b"#", b"comment"]), None)
    if start is None:
        raise Malformed("the header has no '# comment' block")
    end = start + 1
    while lines[end].startswith(b"!"):
        end += 1
    return end


def fingerprint(public_keys):
    """SHA-256 (hex) of the keys' DER SubjectPublicKeyInfos, concatenated."""
    spki = serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo
    return hashlib.sha256(b"".join(k.public_bytes(*spki) for k in public_keys)).hexdigest()


def alg(key):
    return next(name for name, classes in ALGS.items() if isinstance(key, classes))


def order(key):
    return list(ALGS).index(alg(key))


def pem_blocks(path):
    return re.findall(rb"-----BEGIN [A-Z ]+-----.+?-----END [A-Z ]+-----\n?", Path(path).read_bytes(), re.DOTALL)
