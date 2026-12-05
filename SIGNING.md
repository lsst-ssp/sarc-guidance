# RUBIN-SIG: signatures embedded in ADES PSV files

A signed PSV file carries its signatures in its own header, as ordinary ADES comment lines: readers that do not know
them see comments, and the file stays valid ADES. Anyone with the public keys can check, offline, that the file is
byte for byte the one that was signed. `src/rubin_sarc_check/signing.py` implements this statement.

## Signed message

A line is everything up to and including a line feed (`\n`); a carriage return (`\r`) is an ordinary byte of its
line. The signed message is the file's exact bytes, with every line that starts `! line RUBIN-SIG:` removed. Nothing
else is changed: there is no normalisation of line endings or white space. The file must end with a line feed.

Every signature in a file signs the same 64 bytes: the **digest**, SHA-512 of the signed message. Each algorithm
signs the digest as its message (plain Ed25519 and pure ML-DSA over those 64 bytes; not Ed25519ph or HashML-DSA).
Signing a digest of fixed size lets a signer that takes only short messages, such as ssh-agent or a hardware key
store, sign files of any size.

Anything a signer wants signed (who signed, when, with what settings) goes in an ordinary comment line before
signing: the stamp.

## The stamp

The checker writes its stamp at the end of the first `# comment` block, just before the signature block: a
`! line Checked by` line (the checker's version and commit, the UTC time of the check and every setting that
affects the result), wrapped over more `! line` lines as needed, then a `! line this file:` line. It first drops any
stamp already in the file it rewrites, so a stamp planted by the submitter is not signed. The stamp is the lines
from the last `! line Checked by` line in the first `# comment` block to the signature block; `rubin-sarc-verify`
prints it.

## Layout

The signature lines form one block at the end of the first `# comment` block in the file. (A file of several
ADES blocks is signed whole, all its headers and data included; its signature block is in the first `# comment`
block.)

```
# comment
! line Checked by rubin-sarc-check v0.14.0 (commit ...) on 2026-12-04T17:03:12Z --error-floor 0.01 ...
! line this file: non-TNO linkages
! line RUBIN-SIG:v1
! line RUBIN-SIG:1:key:<fingerprint>
! line RUBIN-SIG:1:ed25519:001:<base64>
! line RUBIN-SIG:1:ed25519:002:<base64>
! line RUBIN-SIG:2:key:<fingerprint>
! line RUBIN-SIG:2:ed25519:001:<base64>
! line RUBIN-SIG:2:ed25519:002:<base64>
! line RUBIN-SIG:2:ml-dsa-65:001:<base64>
...
! line RUBIN-SIG:2:ml-dsa-65:062:<base64>
```

- `RUBIN-SIG:v1` opens the block, once.
- `<n>` numbers a signature: a positive integer, unique in the file. It is not signed, so signatures can be
  renumbered, removed, added or merged from other copies of the file freely.
- Each signature is a `key` line followed by one group of lines per algorithm. A signature's lines are
  contiguous.
- `<fingerprint>`: 64 hex digits, the SHA-256 of the key's DER SubjectPublicKeyInfo. For a composite key, of its
  SubjectPublicKeyInfos concatenated, `ed25519` first.
- A group is one algorithm's signature, in standard base64 (RFC 4648, with padding), in chunks of at most 72
  characters, numbered `001`, `002`, ... in order with no gaps.
- Algorithms: `ed25519` (RFC 8032) and `ml-dsa-65` (FIPS 204, pure ML-DSA, empty context). A signature with only
  one group uses a key of that algorithm. A **composite** (hybrid) signature has two groups, `ed25519` and
  `ml-dsa-65`, under one key; it is valid only if both verify.
- Each line of the block is exactly as shown, ending in a bare line feed: no carriage return, no other white space.
- Every `RUBIN-SIG` line must be in this block. A line elsewhere, a broken block, or a file not ending with a line
  feed makes the file malformed, and invalid.

Every value is within the ADES limit of 100 characters (`RUBIN-SIG:10:ml-dsa-65:001:` and 72 characters is 99).
An Ed25519 signature takes 2 lines, an ML-DSA-65 signature 62, a composite 64 (plus the `key` line).

## Keys

Keys are dedicated to RUBIN-SIG and sign nothing else. The verifier's key list (`keys.json`, bundled with the
checker, `--keys` for another) records, for each key, its name, role (e.g. `rubin`), algorithm or algorithms,
public key or keys (PEM) and the date it was retired (or none). A composite key is one entry with two public keys,
one per algorithm.

The verifier refuses a key list in which an entry's algorithms are not those of its public keys, an entry has two
keys of one algorithm, or a public key appears twice (in one entry or two). So the halves of a composite key are
never keys of their own, and each fingerprint names one entry.

## Verification

1. If the file is malformed, it is **invalid**.
2. Each signature is checked on its own. It is valid if its fingerprint is in the key list, its groups are exactly
   the algorithms of that key, and each verifies over the digest with the list's public key. The
   algorithm is always taken from the list, never from the file.
3. A policy names the signatures required. The default requires one: a valid signature by a current `rubin` key
   (not retired) with an accepted algorithm, `ed25519`, `ed25519+ml-dsa-65` or `ml-dsa-65`.
4. The file is **valid** if and only if every requirement is met, each by a signature of its own, and no two by
   the same key.
5. Every other signature (invalid, by an unknown or retired key, or not required) is reported, and changes
   nothing.

So stripping the required signature, changing any byte, or removing half of a composite makes the file invalid;
adding, removing or renumbering any other signature does not change the result.

## Checking by hand

For signature 1, an Ed25519 key whose public key is in `ed.pem` (from `keys.json`):

```sh
LC_ALL=C grep -v '^! line RUBIN-SIG:' file.psv | openssl dgst -sha512 -binary > digest
LC_ALL=C grep '^! line RUBIN-SIG:1:ed25519:' file.psv | cut -d: -f5 | base64 -d > sig
openssl pkeyutl -verify -pubin -inkey ed.pem -rawin -in digest -sigfile sig
```

The colon after `1` keeps signature 1 from matching signature 10; `LC_ALL=C` keeps grep from treating a file with
non-UTF-8 bytes as binary. This checks the signature only: whether the key is a current Rubin key is the key
list's business. An ML-DSA-65 group is checked the same way with OpenSSL 3.5 or later. `rubin-sarc-verify` does
all of it.

## What a valid signature means

That the signed message is the one a current key of the list signed (through its digest): for a Rubin key, that the file passed
`rubin-sarc-check` with `--rubin-verify` (the checker signs nothing else) with the settings and at the time its
stamp states. And no more:

- **No freshness.** A signed file stays valid for as long as its key is current: it can be sent again, any time.
  The stamp's time says when it was checked.
- **Retiring a key retires its signatures.** Every file a retired key signed becomes invalid, whenever it was
  signed. That is the point for a compromised key; for a routine change of key, re-sign any file still in transit.
- **The key list is trusted as installed.** `keys.json` comes with the checker; an older version brings back the
  keys it lists, retired since or not. Verify with a current release.
- **Post-quantum protection** needs a post-quantum key (`ed25519+ml-dsa-65` or `ml-dsa-65`), and starts only once
  no current key of the required role is Ed25519 alone and the policy no longer accepts `ed25519`.
- **The bytes are not unique.** Renumbering, adding or removing signatures, and re-signing (ML-DSA signatures are
  randomised) change the file's bytes, not its validity. To name a signed file, use its digest, which
  `rubin-sarc-verify` prints, not a hash of the file.

## Consequences

- A signed file must travel as unchanged bytes: a conversion of line endings (CRLF), re-padding or re-wrapping
  breaks every signature. Send it as an attachment, not pasted.
- The checker removes any signature block and stamp from a file it rewrites (`--psv-out`): the file it writes is a
  new one.
