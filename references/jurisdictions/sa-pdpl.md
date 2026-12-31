# Saudi Arabia PDPL — records of processing activities (Art. 31)

**Regime code:** `sa-pdpl` (overlay on the GDPR spine). The Personal Data Protection Law
(Royal Decree M/19 as amended by M/148; in force 2023-09-14, enforced from 2024-09-14) puts
the records duty **in the statute itself**: PDPL Art. 31 with detail in Implementing
Regulation Art. 33. Content maps closely onto Art. 30(1); the deltas are a **record-retention
meta-rule** (processing duration **+ 5 years**), an on-request production duty to SDAIA baked
into the records provision, and a **qualified National Register filing** for some controllers.
Read this module before intake and again before delivery on any run declaring `sa-pdpl`.

> **Sourcing status (2026-08-19):** sdaia.gov.sa (including its English RoPA Guideline PDF)
> could not be fetched from this environment; anchors below were corroborated across multiple
> independent secondary sources by web search and carry `[web search — verify]` unless marked
> otherwise. **Volatility banner:** the 2025 draft amendments to the Implementing Regulation
> were never enacted. SDAIA consulted on a revised draft from 6 October to 5 November 2026; no final
> text was found as at late November 2026. It would take effect 60 days after gazetting — re-check
> before reliance. **Numbering caveat:** some trackers cite the records duty as Art. 30
> (original M/19 numbering); pin citations to "PDPL as amended by M/148, Art. 31".

## 1. Instrument and duty

- **PDPL Art. 31 + Implementing Regulation Art. 33:** the **controller** keeps written records
  of processing activities, accurate and up to date, retained for the **duration of processing
  plus 5 years** from completion, and **made available to the Competent Authority on
  request**. `[web search — verify]`
- No freestanding processor-RoPA duty was corroborated — processor duties flow through
  controller contracts (transfer-specific record duties reach processors, see §4). UNVERIFIED
  as an absence; never scaffold a Saudi processor record as statutory.
- **National Register of Controllers** (SDAIA Rules, 2024-09-01, via the National Data
  Governance Platform dgp.sdaia.gov.sa): registration is a **qualified duty** — public
  entities, controllers whose **main activity is processing**, controllers **processing
  sensitive data**, and individuals processing beyond personal/family use. Certificate valid
  up to 5 years; no fee; offshore-controller rules pending. `[web search — verify]`
- Regulator: **Saudi Data & Artificial Intelligence Authority (SDAIA)**.

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

**No small-controller relief exists** — the only out-of-scope processing is an individual's
personal or family use (PDPL Art. 2). Obligations scale **up** for large-scale, continuous,
monitoring or novel-technology processing. Screen consequence: the records duty binds every
in-scope controller regardless of size; the screen's real question is whether the **National
Register filing** categories bite (main-activity processing, sensitive data, public entity).
State that answer in the delivery summary. `[web search — verify]`

## 3. Content crosswalk and field notes

| Spine field | Saudi note |
|---|---|
| `entity.contact` | Art. 31 record opens with the controller's contact details — spine-covered. |
| `purposes`, `data_subjects` | Statutory minimum items. The corroborated list names data-**subject** categories; a distinct personal-data-categories item is UNVERIFIED — produce the full spine anyway (it over-satisfies). |
| `recipients` | "Any entity to which personal data has been or will be disclosed" — record actual and envisaged disclosures. |
| `transfers` | The record must state **whether** data is or will be transferred/disclosed outside the Kingdom. Destination and instrument are Transfer-Regulation documentation (§4) — record them anyway. |
| `retention` | "Expected retention period" is a statutory record item. Separately, the **record itself** is kept processing + 5 years — a meta-clock; note record dates in `docs`. |
| `toms` | A general-security-description item in the record is UNVERIFIED — keep the spine's `toms` regardless. |
| `dpia_ref` | Impact assessments are required for sensitive/high-risk processing under the Implementing Regulation; cite existence only, per the spine's trim rule. |

## 4. Transfers and mechanism vocabulary

**PDPL Art. 29 + Transfer Regulation (2023, amended effective 2024-09-01).** GDPR slugs do not
name these instruments; record the KSA-leg instrument in `docs`:

- **Adequacy** assessed by SDAIA — no published adequacy list was corroborated as of the
  sources reviewed; treat any adequacy claim as UNVERIFIED until the list is located.
- **Appropriate safeguards** (Transfer Reg.): KSA **Standard Contractual Clauses** (first set
  published with the 2024-09 amendments); **Binding Common Rules** (the intra-group analog —
  not EU BCRs; do not reuse the term unmodified); **certificate of accreditation** from a
  SDAIA-licensed body. `[web search — verify]`
- Conditions: no prejudice to national security/vital interests; adequate protection; **data
  minimisation** (only the minimum necessary is transferred — a condition Art. 30 never
  records; note it per transfer). Transfer **risk assessments** attach when relying on
  safeguards/exemptions, with record duties on controllers **and processors**.
  `[web search — verify]`

## 5. Production posture

Internal record, **produced to SDAIA on request** — the production duty sits in the records
provision itself, so the producible-by-design posture of the spine's rendered record fits
exactly. Registered controllers additionally hold a dedicated record within the National Data
Governance Platform (degree of RoPA integration UNVERIFIED). Penalties: PDPL Art. 35 —
sensitive-data disclosure with harmful intent: up to 2 years' imprisonment and/or SAR 3M;
Art. 36 — other violations: warning or fine up to **SAR 5M per violation**, doubling on
repeat. `[web search — verify]`

## 6. Divergence that changes the record

| Area | GDPR spine | Saudi PDPL | Effect on the register |
|---|---|---|---|
| Record lifecycle | No retention rule for the record | Processing duration + 5 years | Keep dated register history; never discard superseded versions early |
| SME relief | Art. 30(5) | None (scope exclusion only) | Screen answer is always "duty applies"; report National-Register status instead |
| Filing | Never filed | Qualified National Register registration (4 categories) | State whether the entity falls in a filing category and the certificate status |
| Transfer vocabulary | Art. 45/46/49 slugs | KSA SCCs, Binding Common Rules, accreditation + minimisation condition | KSA instrument in `docs`; slug stays `unknown` on a pure KSA leg |
| Processor record | Art. 30(2) | Not corroborated | Never present a Saudi processor record as statutory |

## 7. Source notes

- PDPL (M/19 as amended M/148), Arts. 2, 29, 31, 35–36; Implementing Regulation Art. 33
  (record content; written/current; +5-year retention; production on request) — Bird & Bird,
  Clyde & Co, ksapdpl.com/mdmteam trackers; SDAIA's own "Personal Data Processing Activities
  Records Guideline" (sdaia.gov.sa PDF, located but not fetched) is described as based on
  Art. 31 + Reg. Art. 33. `[web search — verify]` (2026-08-19).
- National Register Rules (2024-09-01; dgp.sdaia.gov.sa; qualified categories; ≤5-year
  certificate; no fee) — Bird & Bird, Morgan Lewis, Digital Policy Alert.
  `[web search — verify]`
- Transfer Regulation as amended 2024-09-01 (KSA SCCs, Binding Common Rules, accreditation,
  risk assessments) — Securiti, Mayer Brown, HFW. `[web search — verify]`
- Draft Implementing-Regulation amendments (consultation 6 October to 5 November 2026) — Clyde & Co,
  Wadira, read 2026-12-31. The draft would delete the minimum content list for the record and keep the
  5-year retention. It would also move National Register registration into the Regulation
  and extend it to controllers that transfer data outside the Kingdom.
  `[web search — verify]`
- Full itemised text of Reg. Art. 33 (any security-measures, legal-basis or rights-handling
  element): UNVERIFIED — fetch the official English PDF before asserting.
