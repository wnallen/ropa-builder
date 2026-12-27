# Currency log — ropa-builder

Maintenance record of currency passes. It is not read during a skill run.

## 2026-12-27 — currency pass (full)

Run by: Claude Code (model id not recorded in the repository by session rule). Scripts: capture_fetch.py sha256 b4f20a8a298a, claim_inventory.py sha256 dd63234f7638, ledger_check.py sha256 d81194bc7474. Saves: 37 captured by the hook, 25 written by the pass | sourced rows whose quote is not in page text, only in a fetch tool summary: 11 (ledger rows 6, 7, 10, 12, 13, 14, 15, 16, 17, 19, 21) | sourced rows resting on a save the pass wrote itself: 11 (ledger rows 6, 7, 10, 12, 13, 14, 15, 16, 17, 19, 21). Every sourced row rests on a save the pass wrote: the session's fetch tool could not resolve any official host (all 37 hook saves are failures), so the pages were requested through the session proxy with a shell client and saved as tag-stripped page text (the EDPB letter as text extracted from its PDF). Access: legislation.gov.uk, www.gov.uk, commission.europa.eu and edpb.europa.eu returned the text. eur-lex.europa.eu returned an empty 202 page on every endpoint tried; ico.org.uk and www.consilium.europa.eu returned 403; curia.europa.eu and oeil.secure.europarl.europa.eu redirect to hosts the session could not reach. No secondary site was reachable, so the secondary route was not run for any claim.
Scope: CHANGED 0, WORDING 0, VERIFIED 11, CORROBORATED 0, CONFLICT 1, UNVERIFIABLE 0, NOT CHECKED 543, NOT A CLAIM 6 | in scope 556 of 556 inventoried (full) | P1 blocks with unchecked claims 88 of 89 | pages saved 62. This is the repository's first pass, so it is logged as full, but it was asked for and run on three entries only: the Omnibus IV, EU–US Data Privacy Framework and UK Data (Use and Access) Act entries of `references/guidance.md`. Ledger: `references/currency-ledger/2026-12-27.jsonl`. Files read in full: none. Files not read in full this pass: every file under `references/`, `SKILL.md`, `README.md`, and the legal text in `scripts/`.
Sweep: EU Art. 30(5) / Omnibus IV, EU–US DPF, UK DUAA transfers searched. One hit: Omnibus IV adoption, recorded under Open. The eight overlay regimes in `references/jurisdictions/` were not swept.
Changed: none.
Wording: none.
Upgraded: none. Two entries keep their web-search tag and gained a dated note naming what was read: the DPF entry (EDPB letter) and the UK DUAA entry (the Act, Sch. 7, SI 2026/82).
Corroborated only: none.
Confirmed unchanged: none. The pending appeal C-703/25 P could not be read on an official status page.
Open:
- CONFLICT, `references/guidance.md` Omnibus IV entry: the entry says a provisional agreement was reached on 9 June 2026 and no adoption was found. Web search results (not fetched, so not sources) report that Parliament adopted its first-reading position on 24 November 2026 and the Council adopted the act on 11 December 2026, with the Art. 30(5) threshold at fewer than 1,000 employees, and that Official Journal publication was still awaited in mid-December. If so, the entry's "not yet law" still holds until the act enters into force, but its status line and threshold note are out of date. Resolves on reading the EUR-Lex procedure file 2025/0130(COD) or the Council press release.
- The UK entry's ICO statements (IDTA and Addendum still current, guidance of 15 January 2026, the 30 September 2026 date of the Information Commission) and the 27 December 2031 expiry of the EU's UK adequacy decisions were not read. Resolves on reading ico.org.uk and the renewal decision.
- The DPF entry's appeal status, the Microsoft intervention and the first periodic review were not read. Resolves on reading the Court's case page for C-703/25 P.
Not checked: 543 ledger rows; every block outside the three entries, at the lines the ledger gives. NOT SCANNED files that state law: none identified; the listed files are test fixtures copied from dpia-generator.
New items for decision: none.
