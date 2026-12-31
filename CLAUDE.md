# ropa-builder — notes for maintenance sessions

## Checks

- `python3 scripts/run_regression.py` — the whole suite. Run it after any change.
- `python3 scripts/check_currency_evidence.py` — re-checks every currency ledger against its saved fetches.

## Versioning

`## Version` in `SKILL.md` is canonical and `CHANGELOG.md` must agree with it (the suite checks this).
A change to the suite's size also changes the check count stated in `SKILL.md` and `README.md`.

## Currency passes (legal-currency-pass skill)

- **Fetch with the fetch tool, never a browser or a shell request.** The capture hook only sees the
  fetch tool. In a cloud session the fetch tool is reached through the fetch agent; its results are
  captured and come back as page text. A pass that reads pages any other way has to save them by
  hand, and those saves prove less.
- **One pass per UTC day.** The gate names the ledger by the day's date and refuses to touch an
  earlier ledger, so a second pass on the same day would overwrite the first.
- **A pass starts from the default branch.** The gate compares the working tree with it, so
  unrelated work on the same branch is read as unsourced edits.
- **Commit the evidence last, in its own commit.** After the gate passes and the pass is committed:
  `python3 scripts/check_currency_evidence.py --import <scratch>/fetched <date>`, then
  `python3 scripts/check_currency_evidence.py`, then commit `references/currency-ledger/<date>.fetched/`.
  The gate rejects any file in that folder except the day's ledger, so do not run the gate again
  after this commit; if the ledger must change, drop the evidence commit first.
- Nothing is added to `references/currency-ledger/NO-EVIDENCE`.
