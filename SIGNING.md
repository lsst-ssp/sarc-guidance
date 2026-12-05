# Rubin's signatures

Rubin signs the files it returns for submission with [ades-sign](https://github.com/juriclab/ades-sign), in its
format X-ADES-SIG v1: signatures in the file's own header, as `! line X-ADES-SIG:` comment lines at the end of its
first `# comment` block. ades-sign's [SPEC.md](https://github.com/juriclab/ades-sign/blob/v0.3.0/SPEC.md) states
the format, how signatures are verified, how to check one with OpenSSL alone, and what a valid signature means. This
page states what is Rubin's: its key list, how it signs, and what its signature means.

The checker does not sign, and has nothing to do with keys: signing is a separate step, by a separate program, so
that no code the checker imports ever runs where a private key or its passphrase is.

## Rubin's key list

Rubin's key list is [`keys.json`](keys.json), published with the guidance at
<https://lsst-ssp.github.io/sarc-guidance/keys.json> (deployed, like the guidance, only from version tags). It lists
only Rubin's keys, so ades-sign's default policy, a valid signature by any current key of the list, means "signed by
Rubin". Fetch the current list to verify: an old copy brings back the keys it lists, retired since or not, until
they expire.

## Verifying

```sh
pip install "ades-sign @ git+https://github.com/juriclab/ades-sign@v0.3.0"
curl -sO https://lsst-ssp.github.io/sarc-guidance/keys.json
ades-sign verify file.psv --keylist keys.json
```

It prints `VALID` or `INVALID`, the comment lines just before the signature block (among them the checker's stamp:
its version, the time of the check and its settings), the digest the signatures sign and every signature found.

## Signing (Rubin staff only)

Two steps, the second in its own environment:

```sh
rubin-sarc-check obs.psv --rubin-verify --psv-out checked.psv [...]
ades-sign sign checked.psv signed.psv -k rubin-2026a.pem
```

- **Sign only the checker's output.** A Rubin signature means that the file passed `rubin-sarc-check` with
  `--rubin-verify`, with the settings and at the time its stamp states. The checker writes the stamp at the end of the
  first `# comment` block of every file it writes, so the signature block follows it and the stamp is signed.
- **The stamp is the checker's.** The checker drops any stamp or signature lines, whatever their case or spacing,
  from a file it rewrites: the file it writes is a new one, and a submitter cannot plant a stamp of their own.
- **Install ades-sign on its own** (for example `uv tool install`), not in the checker's environment: a package
  installed there could run code in any Python process started from it.
