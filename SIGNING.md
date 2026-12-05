# Rubin's signatures

The checker signs the files it writes in X-ADES-SIG v1, the format of
[ades-sign](https://github.com/juriclab/ades-sign): signatures in the file's own header, as `! line X-ADES-SIG:`
comment lines at the end of its first `# comment` block. ades-sign's
[SPEC.md](https://github.com/juriclab/ades-sign/blob/v0.2.0/SPEC.md) states the format, how signatures are
verified, how to check one with OpenSSL alone, and what a valid signature means. This page states what Rubin adds:
its keys, its policy and the checker's stamp. `src/rubin_sarc_check/signing.py` implements it.

## Keys

Rubin's key list is `src/rubin_sarc_check/keys.json`, bundled with the checker, in the format of SPEC.md, Keys.
Rubin's keys have the role `rubin`. The list comes with the checker: an older release brings back the keys it
lists, retired since or not, until they expire. Verify with a current release.

## Policy

`rubin-sarc-verify` requires one valid signature by a current `rubin` key whose algorithm is `ed25519`,
`mldsa65-ed25519-sha512` or `ml-dsa-65` (`signing.POLICY`), unless given another policy (`--policy`).

## The stamp

The checker writes a stamp at the end of the first `# comment` block of every file it writes (`--psv-out`):

```
! line Checked by rubin-sarc-check <version> on <UTC time> <settings>
! line this file: ...
```

When it signs, the signature block follows the stamp, so the stamp is signed. `rubin-sarc-verify` shows the stamp
of a file it verifies: the lines from the last `! line Checked by ` line of the first `# comment` block to the
signature block, all `!` lines (or `stamp: none`). The checker removes any signature block and stamp, whatever their
case or spacing, from a file it rewrites: the file it writes is a new one, and a submitter cannot plant a stamp of
their own.

## Signing

`--sign KEYFILE` signs each file written, one signature per key. It requires `--psv-out` and `--rubin-verify`, so a
Rubin signature means that the file passed `rubin-sarc-check` with `--rubin-verify` (the checker signs nothing
else), with the settings and at the time its stamp states.
