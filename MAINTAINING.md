# Maintaining the guidance and the checker

## Publishing the guidance

- `index.md` is the document. Edits on `main` publish nothing.
- To publish, tag a version and push the tag:

  ```sh
  git tag v1.2.3 && git push origin v1.2.3
  ```

  The site rebuilds from the tag in a minute or two (`.github/workflows/pages.yml`, GitHub's Jekyll build). Only
  tags `vX.Y.Z` deploy: the workflow refuses any other ref, and the Pages environment accepts only tags matching
  `v*.*.*`.
- The byline shows the tag and the date of the tagged commit (not the date of the release).

## Versions

- One version for the guidance and the checker: the latest `vX.Y.Z` tag. Between tags an installed checker reports
  e.g. `0.9.1.dev5+g69eca72`, computed by `hatch-vcs`; `hatch_build.py` also records the full commit id and whether
  the tree had uncommitted changes (`src/rubin_sarc_check/_version.py`, git-ignored).
- Run from a checkout (an editable install), the checker asks git instead, so it is never stale:
  `v0.9.0-5-g69eca72-dirty`.
- Every run states the version, the commit and the settings that affect the result: on screen, as the first line
  of `--report` (a `#` comment) and as a `! line` in the `# comment` block of `--psv-out`.

## Page design

- `_layouts/default.html` and `assets/style.css` are the page design. No theme and no plugins.
- The title, the line above it (`eyebrow`) and the byline are in the front matter at the top of `index.md`. An
  optional `status:` line (e.g. `status: "Draft"`) is shown in the byline before the version.
- Files that are not pages (README, RULES, the package, ...) are listed under `exclude` in `_config.yml`.
- To preview locally: `gem install jekyll kramdown-parser-gfm && jekyll serve`.

## The checker

- `src/rubin_sarc_check/` implements [RULES.md](RULES.md). Change RULES.md first and keep the two in step; the
  prose in `index.md` should agree with both.
- Development:

  ```sh
  uv venv && uv pip install -e ".[test]" && .venv/bin/pytest
  ```

  The tests fit orbits, so they need layup's ephemeris data (downloaded on first use).
- `--any-obssubid` accepts any `LSST-<A>-<B>-<id>` or `X05-…` obsSubID (e.g. NV-S), and `--rubin-submitter` allows
  the submitter `V. Rubin LSST`, for checking Rubin's own batches. Both are in `--help`, not the README.
- `--missing-error ARCSEC` fits rows with a blank rmsRA/rmsDec with that weight instead of stopping (the written
  rows stay blank). It too is in `--help` but not in the README.
- `--psv-out FILE` writes the rows to submit to the MPC (passing linkages only; single detections left out except
  for TNOs; rows as read, with the error floor added to rmsRA/rmsDec and rmsCorr rescaled; the header gains a
  `! line Checked by rubin-sarc-check …` comment). Passing TNOs go to a second file, the same name with `.tno` before
  the extension, for the MPC's TNO queue; a part with no passing linkages is not written. The checker is all or
  nothing: if any linkage fails, neither file is written. It is in `--help` but deliberately not in the README, so that submitters send
  their linkages to us rather than straight to the MPC.

## Signing (Rubin staff only)

Signatures are X-ADES-SIG v1, from [ades-sign](https://github.com/juriclab/ades-sign), whose SPEC.md states the
format and how signatures are verified; the checker depends on a tagged release of it (`pyproject.toml`). Changes
to the format go to ades-sign. [SIGNING.md](SIGNING.md) states what Rubin adds (its keys, policy and the stamp);
`src/rubin_sarc_check/signing.py` implements it. Change SIGNING.md first.

- `--sign KEYFILE` (with `--psv-out` and `--rubin-verify`, repeatable) signs each file written, one signature per
  key: a Rubin signature means the file passed the database check too. It is in `--help`, not the README. The
  checker drops any signature block and stamp from a file it rewrites. It reads the passphrase of an encrypted key
  from `ADES_SIGN_PASSPHRASE`, or asks for it at a terminal (and removes the variable from its environment once
  read, so no worker process inherits it), warns if a key is not encrypted, or is not a current key of the bundled
  `keys.json` (its signatures would not verify), and checks every signature it makes.
- `ades-sign keygen OUT.pem --name NAME --role rubin [--alg ALG] [--expires YYYY-MM-DD]` (installed with the
  checker) makes a key (RFC 10073's composite `mldsa65-ed25519-sha512` by default; `--alg ed25519` for now, see
  the plan below) that expires on the date given (default: in two years). It writes the private key (mode 0600;
  encrypted with scrypt, the passphrase from `ADES_SIGN_PASSPHRASE` or asked for) and prints its entry for
  `src/rubin_sarc_check/keys.json` and its fingerprint. The scrypt setting (N = 2^17) is above the default memory
  limit of the `openssl` command, which cannot decrypt such a key; pyca `cryptography` can. Private keys never go
  in the repository.
- `keys.json` is the key list bundled with the checker; `rubin-sarc-verify` uses it unless given `--keylist`, and
  refuses a list that is not exactly as ades-sign's SPEC.md, Keys, states. Adding or retiring a key (set `retired`
  to the date) is a change to it, released with a version tag. Retiring a key, or its expiry, invalidates every
  file it signed (SPEC.md, What a valid signature means): make a new key well before the current one expires.
- The default policy (`signing.POLICY`) requires one valid signature by a current `rubin` key with an accepted
  algorithm. When Ed25519 alone is no longer acceptable (NIST deprecates it after 2030), drop `ed25519` from it
  and retire the Ed25519-only keys: only then do the composite keys protect against a quantum computer.
- Plan: start with Ed25519; move to `mldsa65-ed25519-sha512` once the MPC confirms that a `# comment` block of ~65
  lines is fine.

## Rubin verification (Rubin staff only)

Nothing in this section applies to submitters: it needs Rubin's internal databases and an account on them.

- `--rubin-verify` checks every row against `ssp.SubmittableSources` in Rubin's ClickHouse by its obsSubID, and
  fails a linkage (rule `database`, RULES.md) if any of its rows is missing or disagrees. `--rubin-report FILE`
  writes every row that fails, with the field and both values (CSV). Both are in `--help`, not in the README. More
  internal checks will be added under the same flag.
- Install the `rubin` extra (clickhouse-connect and astropy): `uv pip install -e ".[test,rubin]"`.
- Settings: `~/.config/rubin-sarc-check/config.toml` (or under `$XDG_CONFIG_HOME`); ask the SSP team for the values:

  ```toml
  [rubin]
  host = "<ClickHouse host>"
  port = 8123  # the default
  database = "<database>"
  user = "<read-only account>"
  ```

  `SSP_CH_HOST`, `SSP_CH_PORT`, `SSP_CH_DATABASE` and `SSP_CH_USER` override them.
- The password is never in the config file nor on the command line: it comes from `SSP_CH_PASSWORD`, or else from
  the matching line of `~/.chpass` (pgpass format, `host:port:database:user:password`, mode 0600).
- The database connection is always direct: it ignores http_proxy/https_proxy.
- `tests/data/example.db.csv` holds the database rows for the guidance's example, so the tests run without the
  database; `test_rubin_verification_live` checks that they still match it, and is skipped without the settings.

## History

The guidance was converted from a Claude Doc on 2026-11-30; this repository is now its source.
