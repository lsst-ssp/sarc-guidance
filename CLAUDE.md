# sarc-guidance — notes for AI-assisted work

- `index.md` is the published guidance (GitHub Pages, deployed only from `vX.Y.Z` tags). `MAINTAINING.md` is how to
  publish, the page design and checker development; `README.md` is for people using the checker.
- `RULES.md` is the exact statement of the linkage rules. `src/rubin_sarc_check/` implements them; keep the two in
  step, and change RULES.md first. The prose in `index.md` should agree with RULES.md.
- Signatures are X-ADES-SIG, from the ades-sign package (github.com/juriclab/ades-sign; its SPEC.md states the
  format, and changes to it go there). `SIGNING.md` states Rubin's use of it (keys, policy, stamp); `signing.py`
  implements that. Same rule: change SIGNING.md first.
- Code style: assume inputs are well formed and fail fast; no workarounds for malformed data. Keep functions small
  and simple.
- Tests: a few end-to-end tests of likely real problems, not exhaustive per-function unit tests.
- Never change a measurement: the checker writes rows as read, except that the error floor is added in quadrature to
  rmsRA/rmsDec (and rmsCorr rescaled to keep the covariance). A blank stays blank: the floor never fills one, and the
  missing-error weight affects only the orbit fit.
