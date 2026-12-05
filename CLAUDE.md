# sarc-guidance — notes for AI-assisted work

- `index.md` is the published guidance (GitHub Pages, deployed only from `vX.Y.Z` tags). `MAINTAINING.md` is how to
  publish, the page design and checker development; `README.md` is for people using the checker.
- `RULES.md` is the exact statement of the linkage rules. `src/rubin_sarc_check/` implements them; keep the two in
  step, and change RULES.md first. The prose in `index.md` should agree with RULES.md.
- Signing is not the checker's: Rubin signs the checker's output with ades-sign (github.com/juriclab/ades-sign),
  a separate program in its own environment. `SIGNING.md` states the procedure; `keys.json` is Rubin's key list,
  published with the guidance. Never add code that handles keys or passphrases to the checker.
- Code style: assume inputs are well formed and fail fast; no workarounds for malformed data. Keep functions small
  and simple.
- Tests: a few end-to-end tests of likely real problems, not exhaustive per-function unit tests.
- Never change a measurement: the checker writes rows as read, except that the error floor is added in quadrature to
  rmsRA/rmsDec (and rmsCorr rescaled to keep the covariance). A blank stays blank: the floor never fills one, and the
  missing-error weight affects only the orbit fit.
