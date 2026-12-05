"""RUBIN-SIG: signatures embedded in the "# comment" block of an ADES PSV file (SIGNING.md)."""

import base64
import datetime
import hashlib
import json
import os
import re
import textwrap
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519, mldsa

PREFIX = b"! line RUBIN-SIG:"
STAMP = b"! line Checked by "  # the first line of the checker's stamp
CHUNK = 76  # base64 characters per line (as in MIME)
COMPOSITE = "mldsa65-ed25519-sha512"  # RFC 10073's MLDSA65-Ed25519-SHA512
ALGS = {  # name: the private key classes of its parts, in the order RFC 10073 puts them
    "ed25519": (ed25519.Ed25519PrivateKey,),
    "ml-dsa-65": (mldsa.MLDSA65PrivateKey,),
    COMPOSITE: (mldsa.MLDSA65PrivateKey, ed25519.Ed25519PrivateKey),
}
# RFC 10073: what the composite's parts sign is DOMAIN || LABEL || 0x00 (an empty context) || digest; ML-DSA-65
# signs it with LABEL as its context. The composite public key's SubjectPublicKeyInfo has the algorithm OID.
DOMAIN = b"CompositeAlgorithmSignatures2025"
LABEL = b"COMPSIG-MLDSA65-Ed25519-SHA512"
OID = bytes.fromhex("2b06010505070630")  # 1.3.6.1.5.5.7.6.48
MLDSA65_PUBLIC, MLDSA65_SIGNATURE = 1952, 3309  # bytes
KEYS = Path(__file__).with_name("keys.json")  # the key list bundled with the checker
POLICY = {"require": [{"role": "rubin", "algs": ["ed25519", COMPOSITE, "ml-dsa-65"]}]}
PASSPHRASE = "RUBIN_SIG_PASSPHRASE"  # environment variable: the passphrase of encrypted private keys
LINE = re.compile(rb"([1-9][0-9]*):(?:key:([0-9a-f]{64})|alg:([a-z0-9-]{1,40})|([0-9]{3}):([A-Za-z0-9+/=]{1,76}))")


class Malformed(ValueError):
    pass


# Signing


def sign(data, keys):
    """data (a PSV file's bytes) with a signature added by each of keys (each a list of private keys, two for a
    composite) at the end of its "# comment" block."""
    lines, block, sigs = parse(data)
    d = digest(data)
    new = [] if block else [PREFIX + b"v1\n"]
    n = max(sigs, default=0)
    for key in keys:
        n += 1
        key = ordered(key)
        new += signature_lines(n, fingerprint(spki([k.public_key() for k in key])), algorithm(key), signature(key, d))
    at = block.stop if block else comment_end(lines)
    return b"".join(lines[:at] + new + lines[at:])


def signature(keys, d):
    """The signature of a digest by a key (its private keys, in order)."""
    if len(keys) == 1:
        return keys[0].sign(d)
    m = composite_message(d)
    return keys[0].sign(m, LABEL) + keys[1].sign(m)


def signature_lines(n, fp, alg, sig):
    """The lines of signature n."""
    chunks = textwrap.wrap(base64.b64encode(sig).decode(), CHUNK)
    lines = [f"{n}:key:{fp}", f"{n}:alg:{alg}"] + [f"{n}:{i:03d}:{c}" for i, c in enumerate(chunks, 1)]
    return [PREFIX + x.encode() + b"\n" for x in lines]


def passphrase():
    """The passphrase of encrypted private keys (or None), taken out of the environment so that no process started
    later inherits it."""
    return os.environ.pop(PASSPHRASE, None) or None


def load_private(path, password):
    """The private keys in a PEM file: one, or two for a composite key."""
    return [serialization.load_pem_private_key(b, password and password.encode()) for b in pem_blocks(path)]


def new_key(alg, path, password):
    """Write a new private key of algorithm alg to path, readable by its owner only, encrypted with password (if not
    None); return its private keys."""
    keys = [c.generate() for c in ALGS[alg]]
    crypt = serialization.BestAvailableEncryption(password.encode()) if password else serialization.NoEncryption()
    pem = b"".join(k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, crypt) for k in keys)
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
        f.write(pem)
    return keys


def key_entry(name, role, keys):
    """The key list's entry for a key (its private keys)."""
    der = spki([k.public_key() for k in ordered(keys)])
    lines = textwrap.wrap(base64.b64encode(der).decode(), 64)
    pem = "\n".join(["-----BEGIN PUBLIC KEY-----", *lines, "-----END PUBLIC KEY-----", ""])
    return {"name": name, "role": role, "alg": algorithm(keys), "public": pem, "retired": None}


# Verification


def verify(data, keys, policy=POLICY, today=None):
    """(valid, report lines) of a PSV file's bytes, against a key list (from keyring) and a policy."""
    try:
        lines, block, sigs = parse(data)
    except Malformed as e:
        return False, [f"malformed: {e}"]
    today = today or datetime.date.today()
    d = digest(data)
    status = {n: check(d, alg, sig, keys.get(fp), today) for n, (fp, alg, sig) in sigs.items()}
    good = [(n, sigs[n][0]) for n in sorted(sigs) if status[n] == "valid"]
    options = [[(n, fp) for n, fp in good if keys[fp]["role"] == r["role"] and keys[fp]["alg"] in r["algs"]]
               for r in policy["require"]]  # fmt: skip
    met = match(options)
    report = [f"stamp: {x.decode(errors='replace').rstrip()}" for x in stamp(lines, block)]
    report.append(f"digest: sha512 {d.hex()}")
    for i, (r, o) in enumerate(zip(policy["require"], options, strict=True)):
        want = f"required {i + 1}, a current {r['role']} key ({', '.join(r['algs'])}):"
        if met:
            report.append(f"{want} signature {met[i]} ({describe(keys[sigs[met[i]][0]])})")
        else:
            report.append(f"{want} {'not met: no signature of its own, by a key of its own' if o else 'none'}")
    for n, (fp, alg, _) in sorted(sigs.items()):
        if n not in (met or []):
            who = describe(keys[fp]) if fp in keys else f"{fp}, alg line {alg}"
            report.append(f"other: signature {n} ({who}): {status[n]}")
    return met is not None, report


def match(options, taken=()):
    """A signature number for each requirement (options: its valid (number, fingerprint)s), no key used twice; or
    None."""
    if not options:
        return []
    for n, fp in options[0]:
        if fp not in taken:
            rest = match(options[1:], (*taken, fp))
            if rest is not None:
                return [n, *rest]
    return None


def check(d, alg, text, entry, today):
    """A signature's status (alg: its alg line; text: its base64): valid, or why not."""
    if entry is None:
        return "unknown key"
    if alg != entry["alg"]:
        return f"its alg line ({alg}) is not its key's algorithm ({entry['alg']})"
    try:
        verify_signature(entry["keys"], d, base64.b64decode(text, validate=True))
    except (InvalidSignature, ValueError):
        return f"{entry['alg']} does not verify"
    if entry["retired"] is not None and datetime.date.fromisoformat(entry["retired"]) <= today:
        return f"valid, but its key was retired on {entry['retired']}"
    return "valid"


def verify_signature(keys, d, sig):
    """Raise InvalidSignature unless sig is a key's (its public keys, in order) signature of a digest."""
    if len(keys) == 1:
        return keys[0].verify(sig, d)
    if len(sig) != MLDSA65_SIGNATURE + 64:
        raise InvalidSignature
    m = composite_message(d)
    keys[0].verify(sig[:MLDSA65_SIGNATURE], m, LABEL)
    keys[1].verify(sig[MLDSA65_SIGNATURE:], m)


def describe(entry):
    return f"{entry['name']}, {entry['role']}, {entry['alg']}"


def keyring(path=KEYS):
    """The key list at path, checked (SIGNING.md, Keys): {fingerprint: its entry, with its public keys, in order, as
    "keys"}."""
    keys, seen = {}, set()
    for e in json.loads(Path(path).read_text())["keys"]:
        der = base64.b64decode("".join(x for x in e["public"].splitlines() if not x.startswith("-----")))
        public = from_spki(der)
        if algorithm(public) != e["alg"]:
            raise ValueError(f"key list: {e['name']}: its algorithm is not that of its public key")
        for k in public:
            if k.public_bytes_raw() in seen:
                raise ValueError(f"key list: {e['name']}: a public key that appears twice")
            seen.add(k.public_bytes_raw())
        keys[fingerprint(spki(public))] = {**e, "keys": public}
    return keys


# Keys


def algorithm(keys):
    """The algorithm of a key (its private or public keys)."""
    kinds = tuple(kind(k) for k in ordered(keys))
    alg = {("ed25519",): "ed25519", ("ml-dsa-65",): "ml-dsa-65", ("ml-dsa-65", "ed25519"): COMPOSITE}.get(kinds)
    if alg is None:
        raise ValueError(f"not a key of RUBIN-SIG: {' + '.join(kinds)}")
    return alg


def kind(key):
    """The algorithm of a single private or public key."""
    if isinstance(key, (ed25519.Ed25519PrivateKey, ed25519.Ed25519PublicKey)):
        return "ed25519"
    if isinstance(key, (mldsa.MLDSA65PrivateKey, mldsa.MLDSA65PublicKey)):
        return "ml-dsa-65"
    raise ValueError(f"not a key of RUBIN-SIG: {type(key).__name__}")


def ordered(keys):
    """A key's private or public keys in the order of its algorithm's parts: ML-DSA-65 first."""
    return sorted(keys, key=lambda k: kind(k) != "ml-dsa-65")


def spki(public):
    """A key's DER SubjectPublicKeyInfo (public: its public keys, in order); RFC 10073's for a composite."""
    if len(public) == 1:
        return public[0].public_bytes(serialization.Encoding.DER, serialization.PublicFormat.SubjectPublicKeyInfo)
    return composite_spki(b"".join(k.public_bytes_raw() for k in public))


def from_spki(der):
    """A key's public keys, in order, from its DER SubjectPublicKeyInfo."""
    head = composite_spki(bytes(MLDSA65_PUBLIC + 32))[:-MLDSA65_PUBLIC - 32]  # fmt: skip
    if not der.startswith(head):
        return [serialization.load_der_public_key(der)]
    raw = der[len(head) :]
    if len(raw) != MLDSA65_PUBLIC + 32:
        raise ValueError("a composite public key of the wrong length")
    return [mldsa.MLDSA65PublicKey.from_public_bytes(raw[:MLDSA65_PUBLIC]),
            ed25519.Ed25519PublicKey.from_public_bytes(raw[MLDSA65_PUBLIC:])]  # fmt: skip


def composite_spki(raw):
    """RFC 10073's SubjectPublicKeyInfo of a composite key (raw: the ML-DSA-65 public key, then the Ed25519 one)."""
    return der(0x30, der(0x30, der(0x06, OID)) + der(0x03, b"\0" + raw))


def der(tag, body):
    """A DER element."""
    n = len(body)
    length = (
        bytes([n]) if n < 128 else bytes([0x80 | (n.bit_length() + 7) // 8]) + n.to_bytes((n.bit_length() + 7) // 8)
    )
    return bytes([tag]) + length + body


def composite_message(d):
    return DOMAIN + LABEL + b"\0" + d


def fingerprint(info):
    """SHA-256 (hex) of a DER SubjectPublicKeyInfo."""
    return hashlib.sha256(info).hexdigest()


def pem_blocks(path):
    return re.findall(rb"-----BEGIN [A-Z ]+-----.+?-----END [A-Z ]+-----\n?", Path(path).read_bytes(), re.DOTALL)


# The format


def split(data):
    """data's lines, each ending with its line feed (but the last, if data does not end with one)."""
    return re.findall(rb"[^\n]*\n|[^\n]+\Z", data)


def message(data):
    """The signed message: data without its RUBIN-SIG lines."""
    return b"".join(x for x in split(data) if not x.startswith(PREFIX))


def digest(data):
    """What every signature signs: the SHA-512 of the signed message."""
    return hashlib.sha512(message(data)).digest()


def parse(data):
    """(lines, the slice of lines holding the RUBIN-SIG block or None, {n: (fingerprint, algorithm, base64)})."""
    if not data.endswith(b"\n"):
        raise Malformed("the file does not end with a line feed")
    lines = split(data)
    at = [i for i, x in enumerate(lines) if x.startswith(PREFIX)]
    if not at:
        return lines, None, {}
    block = slice(at[0], at[-1] + 1)
    if at != list(range(block.start, block.stop)):
        raise Malformed("the RUBIN-SIG lines are not one block")
    if block.stop != comment_end(lines) or lines[block.start] != PREFIX + b"v1\n":
        raise Malformed(
            "the RUBIN-SIG block does not start with RUBIN-SIG:v1 at the end of the first '# comment' block"
        )
    sigs, last = {}, None
    for x in lines[block.start + 1 : block.stop]:
        m = LINE.fullmatch(x[len(PREFIX) : -1])
        if not m:
            raise Malformed(f"not a RUBIN-SIG line: {x.decode(errors='replace').strip()}")
        n, fp, alg, k, chunk = int(m[1]), m[2], m[3], m[4], m[5]
        if fp:
            if n in sigs:
                raise Malformed(f"signature {n} appears twice")
            sigs[n], last = [fp.decode(), None, []], n
            continue
        if n != last or (alg is not None) != (sigs[n][1] is None):  # one alg line, right after the key line
            raise Malformed(f"signature {n}: a line out of place")
        if alg is not None:
            sigs[n][1] = alg.decode()
            continue
        sigs[n][2].append(chunk)
        if int(k) != len(sigs[n][2]):
            raise Malformed(f"signature {n}: lines out of order")
    if any(not chunks for _, _, chunks in sigs.values()):
        raise Malformed("a signature has no signature lines")
    return lines, block, {n: (fp, alg, b"".join(c)) for n, (fp, alg, c) in sigs.items()}


def stamp(lines, block):
    """The stamp: the lines from the last "Checked by" line of the first "# comment" block to the signature
    block."""
    if block is None:
        return []
    start = next((i for i in range(block.start - 1, -1, -1) if lines[i].startswith(STAMP)), None)
    head = lines[start : block.start] if start is not None else []
    return head if all(x.startswith(b"!") for x in head) else []


def comment_end(lines):
    """The index of the line after the file's first "# comment" block."""
    start = next((i for i, x in enumerate(lines) if x.split() == [b"#", b"comment"]), None)
    if start is None:
        raise Malformed("the header has no '# comment' block")
    end = start + 1
    while end < len(lines) and lines[end].startswith(b"!"):
        end += 1
    return end
