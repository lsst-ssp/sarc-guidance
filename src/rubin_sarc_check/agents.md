### For scripts and agents

A script or an AI agent can check and sign a file with the checker's `--sign` option. It uploads the file to the submission site, waits for the site's check, and writes the signed files:

```sh
pip install git+https://github.com/lsst-ssp/sarc-guidance
rubin-sarc-check linkages.psv          # optional: check it here first
rubin-sarc-check linkages.psv --sign   # the site's check; if every linkage passes, the signed files
```

It writes `linkages.signed.psv` and, if some linkages are TNOs, `linkages.signed.tno.psv`: `--psv-out` chooses the names. It then prints how to send them to the MPC (above: *Sending the signed files to the MPC*) and writes `linkages.ticket.txt`, the MPC ticket's text, ready to paste. Opening the ticket needs a person: the MPC's form has a CAPTCHA. The signed files are a subset ready for the MPC, not a replacement for your file: they leave out what the MPC can't take yet, the single nights of linkages that are not TNOs. Keep your original file, and publish the original wherever you publish the discovery (Skydex, for example).

`--sign` needs a GitHub login, which the site uses only to learn your username. It uses `$GITHUB_TOKEN`, `$GH_TOKEN` or the GitHub CLI's login (`gh auth login`), in that order. Without the CLI, create a token at <https://github.com/settings/personal-access-tokens/new>, give it no permissions (it then can't read or change anything), and `export GITHUB_TOKEN=<the token>`. When you log in to the site with the same GitHub account, you see these uploads there too, and can ask for a review from a file's page.

It exits with 0 if the files were signed; 1 if some linkages fail (nothing is signed; it prints them, with the file's page); 2 if the file could not be checked (it says why); 3 without a GitHub login; 4 to try again later (a limit was reached, or the site is unavailable). Failing doesn't make a linkage wrong: the criteria follow what the MPC can accept now, so a linkage you are confident in can still be published elsewhere, unless it fails `known-object` (it isn't new) or `database` (the file's values don't match Rubin's: fix the file). Ask the user before running it: it sends the file to Rubin.
