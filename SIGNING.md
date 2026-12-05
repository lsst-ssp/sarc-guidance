# RUBIN-SIG: signatures embedded in ADES PSV files

A signed PSV file carries its signatures in its own header, as ordinary ADES comment lines: readers that do not know
them see comments, and the file stays valid ADES. Anyone with the public keys can check, offline, that the file is
byte for byte the one that was signed. `src/rubin_sarc_check/signing.py` implements this statement.

## Signed message

A line is everything up to and including a line feed (`\n`); a carriage return (`\r`) is an ordinary byte of its
line. The signed message is the file's exact bytes, with every line that starts `! line RUBIN-SIG:` removed. Nothing
else is changed: there is no normalisation of line endings or white space. The file must end with a line feed and
contain no NUL byte.

Every signature in a file signs the **digest**: the 64 bytes of the SHA-512 of the signed message, bound to
RUBIN-SIG by the context `RUBIN-SIG:v1` (see Algorithms). Signing a digest of fixed size lets a signer that takes
only short messages, such as a hardware key store, sign files of any size.

Anything a signer wants signed (who signed, when, with what settings) goes in an ordinary comment line before
signing: the stamp.

## The stamp

The checker writes its stamp at the end of the first `# comment` block, just before the signature block: a
`! line Checked by` line (the checker's version and commit, the UTC time of the check and every setting that
affects the result), wrapped over more `! line` lines as needed, then a `! line this file:` line. It first drops any
stamp already in the file it rewrites, and anything like one (whatever its case and spacing), so a stamp planted by
the submitter is not signed. The stamp is the lines from the last `! line Checked by` line in the first `# comment`
block to the signature block; `rubin-sarc-verify` prints it, or says that there is none.

## Algorithms

The context `RUBIN-SIG:v1` (12 ASCII bytes) ties every signature to RUBIN-SIG, so that a signature made by the same
key for any other purpose is not a RUBIN-SIG signature.

- `ed25519`: Ed25519 (RFC 8032; plain Ed25519, not Ed25519ph) over `"RUBIN-SIG:v1" || 0x00 || digest` (77 bytes).
  64 bytes.
- `ml-dsa-65`: ML-DSA-65 (FIPS 204; pure ML-DSA, not HashML-DSA) over the digest, with the context `RUBIN-SIG:v1`.
  3,309 bytes.
- `mldsa65-ed25519-sha512`: the composite (hybrid) MLDSA65-Ed25519-SHA512 of RFC 10073, with the application context
  `RUBIN-SIG:v1`, valid only if both of its parts verify. As that RFC states, both parts sign

  ```
  M' = "CompositeAlgorithmSignatures2025" || "COMPSIG-MLDSA65-Ed25519-SHA512" || 0x0c || "RUBIN-SIG:v1" || digest
  ```

  (0x0c is the length of the context), ML-DSA-65 with the context `COMPSIG-MLDSA65-Ed25519-SHA512` and Ed25519
  plainly. The signature is the ML-DSA-65 signature followed by the Ed25519 one, 3,373 bytes. Its parts sign `M'`,
  never the digest itself, so neither is a signature of the file by a key of its own. In the RFC's terms the
  composite signs the signed message, with the context `RUBIN-SIG:v1`: an implementation of RFC 10073 checks it
  given the signed message (it computes the digest itself), or given the digest through a prehash interface.

The prehashed variants Ed25519ph and HashML-DSA are not used: RFC 8032 advises against Ed25519ph, and RFC 10073
does its own hashing with pure ML-DSA, as RUBIN-SIG does.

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
! line RUBIN-SIG:1:alg:ed25519
! line RUBIN-SIG:1:001:<base64>
! line RUBIN-SIG:1:002:<base64>
! line RUBIN-SIG:2:key:<fingerprint>
! line RUBIN-SIG:2:alg:mldsa65-ed25519-sha512
! line RUBIN-SIG:2:001:<base64>
...
! line RUBIN-SIG:2:060:<base64>
```

- `RUBIN-SIG:v1` opens the block, once. The first `# comment` block is the first line that is `#` and `comment`
  separated by spaces or tabs, and the `!` lines after it.
- `<n>` numbers a signature: a positive integer of at most four digits, unique in the file. It is not signed, so
  signatures can be renumbered, removed, added or merged from other copies of the file freely.
- Each signature is a `key` line, an `alg` line, then its signature lines. A signature's lines are contiguous.
- `<fingerprint>`: 64 hex digits, the SHA-256 of the key's DER SubjectPublicKeyInfo. For a composite key, that of
  RFC 10073 (algorithm `1.3.6.1.5.5.7.6.48`, no parameters; the ML-DSA-65 public key followed by the Ed25519 one).
- `alg` names the signature's algorithm, so that people reading the file can see it. It is not signed, and it must
  name the algorithm of the signature's key in the key list: a signature whose `alg` line names another is
  invalid.
- The signature, in canonical standard base64 (RFC 4648, with padding, and unused bits zero), in chunks of 76
  characters (as in MIME, RFC 2045) but the last, numbered `001`, `002`, ... in order with no gaps.
- Each line of the block is exactly as shown, ending in a bare line feed: no carriage return, no other white space.
- Every `RUBIN-SIG` line must be in this block. A line elsewhere, a broken block, a file not ending with a line
  feed, or a NUL byte anywhere makes the file malformed, and invalid.

Every value is within the ADES limit of 100 characters (`RUBIN-SIG:9999:001:` and 76 characters is 95). An Ed25519
signature takes 2 lines, an ML-DSA-65 signature 59, a composite 60 (plus the `key` and `alg` lines).

## Keys

Keys are dedicated to RUBIN-SIG and sign nothing else. The verifier's key list (`keys.json`, bundled with the
checker, `--keys` for another) records, for each key, exactly: its `name`, `role` (e.g. `rubin`), `alg`, `public`
key (its SubjectPublicKeyInfo, in PEM), the date it `expires` (fixed when the key is made) and the date it was
`retired` (or null). Dates are ISO 8601 (`2028-12-05`), in UTC.

The verifier refuses a key list with an entry that is not so, whose algorithm is not that of its public key, or a
public key that appears twice (as a key, or as a part of a composite key). So the parts of a composite key are
never keys of their own, and each fingerprint names one entry.

A key is **current** until the day it expires or is retired, whichever comes first: a key list, however old, stops
trusting a key when it expires.

A private key is kept in a PEM file: a PKCS#8 key, or two (ML-DSA-65 first) for a composite. It is encrypted with
a passphrase (PBES2: scrypt with N = 2^17, r = 8, p = 1, and AES-256-CBC), unless made without one.

## Verification

1. If the file is malformed, it is **invalid**.
2. Each signature is checked on its own. It is valid if its fingerprint is in the key list, its `alg` line names
   that key's algorithm, and it verifies with the list's public key and algorithm. The algorithm used is always the
   list's: the `alg` line is only checked against it.
3. A policy names the signatures required: at least one, each by a role and the algorithms accepted. The default
   requires one: a valid signature by a current `rubin` key with an accepted algorithm, `ed25519`,
   `mldsa65-ed25519-sha512` or `ml-dsa-65`.
4. The file is **valid** if and only if every requirement is met, each by a signature of its own, and no two by
   the same key.
5. Every other signature (invalid, by an unknown, expired or retired key, or not required) is reported, and changes
   nothing.

So stripping the required signature, changing any byte of the signed message, changing the required signature's
`alg` line or its base64, or removing half of a composite makes the file invalid; adding, removing or renumbering
any other signature does not change the result.

`rubin-sarc-verify` shows any text it takes from a file with its control characters escaped (`\x1b`), so a file
cannot rewrite what it prints.

## Checking by hand

For signature 1, an Ed25519 key whose public key is in `ed.pem` (from `keys.json`):

```sh
LC_ALL=C grep -av '^! line RUBIN-SIG:' file.psv | openssl dgst -sha512 -binary > digest
{ printf 'RUBIN-SIG:v1\000'; cat digest; } > m
LC_ALL=C grep -a '^! line RUBIN-SIG:1:[0-9]' file.psv | cut -d: -f4 | base64 -d > sig
openssl pkeyutl -verify -pubin -inkey ed.pem -rawin -in m -sigfile sig
```

The colon after `1` keeps signature 1 from matching signature 10, and `[0-9]` picks its signature lines.
`LC_ALL=C` and `-a` keep grep from treating the file as binary, which would make it stop reading (at a NUL byte,
say) and drop the rest of the file. This checks the signature only, not the format (a NUL byte, the block's place,
the final line feed) nor whether the key is a current Rubin key: `rubin-sarc-verify` does all of it. An ML-DSA-65
signature is checked over `digest`, with the context `RUBIN-SIG:v1`, with OpenSSL 3.5 or later.

For the Ed25519 part of a composite signature 1, whose public key is in `composite.pem`, after the first line
above (the 12 bytes of `printf` before the key make it an Ed25519 public key):

```sh
{ printf 'CompositeAlgorithmSignatures2025COMPSIG-MLDSA65-Ed25519-SHA512\014RUBIN-SIG:v1'; cat digest; } > m
LC_ALL=C grep -a '^! line RUBIN-SIG:1:[0-9]' file.psv | cut -d: -f4 | base64 -d | tail -c 64 > sig
{ printf '\060\052\060\005\006\003\053\145\160\003\041\000'; sed '1d;$d' composite.pem | base64 -d | tail -c 32; } > ed.der
openssl pkeyutl -verify -pubin -keyform DER -inkey ed.der -rawin -in m -sigfile sig
```

Its ML-DSA-65 part (the first 3,309 bytes) is checked over `m` with the context `COMPSIG-MLDSA65-Ed25519-SHA512`,
with OpenSSL 3.5 or later.

## What a valid signature means

That the signed message is the one a current key of the list signed (through its digest): for a Rubin key, that
the file passed `rubin-sarc-check` with `--rubin-verify` (the checker signs nothing else) with the settings and at
the time its stamp states. And no more:

- **No freshness.** A signed file stays valid for as long as its key is current: it can be sent again, any time.
  The stamp's time says when it was checked.
- **Retiring a key retires its signatures.** Every file a retired or expired key signed becomes invalid, whenever
  it was signed. That is the point for a compromised key; for a routine change of key, re-sign any file still in
  transit.
- **The key list is trusted as installed.** `keys.json` comes with the checker; an older version brings back the
  keys it lists, retired since or not, until they expire. Verify with a current release.
- **Post-quantum protection** needs a post-quantum key (`mldsa65-ed25519-sha512` or `ml-dsa-65`), and starts only
  once no current key of the required role is Ed25519 alone and the policy no longer accepts `ed25519`.
- **The bytes are not unique.** The signature lines of the required signature are fixed by its signature, but its
  number is not; other signatures can be added, removed or renumbered, and any signature by an unknown key carries
  whatever base64 it likes, unsigned. Re-signing changes the bytes too (ML-DSA signatures are randomised). To name a
  signed file, use its digest, which `rubin-sarc-verify` prints, not a hash of the file.

## Consequences

- A signed file must travel as unchanged bytes: a conversion of line endings (CRLF), re-padding or re-wrapping
  breaks every signature. Send it as an attachment, not pasted.
- The checker removes any signature block and stamp from a file it rewrites (`--psv-out`): the file it writes is a
  new one.
