# South Africa POPIA — s. 17 documentation via the PAIA manual

**Regime code:** `za-popia` (overlay on the GDPR spine). POPIA (Act 4 of 2013) s. 17 requires
the **responsible party** (controller-analog) to maintain documentation of all processing
operations — discharged through the **PAIA manual** (Promotion of Access to Information Act,
s. 51 for private bodies, s. 14 for public bodies), which POPIA amended to carry the
processing items. The structural inversion this module exists for: the manual is a **public
document** (website + on request) — the *opposite* production posture from Art. 30(4)'s
regulator-only record. Read this module before intake and again before delivery on any run
declaring `za-popia`.

> **Sourcing status (2026-08-19):** official texts (justice.gov.za, inforegulator.org.za)
> could not be fetched from this environment; anchors below were corroborated across multiple
> independent secondary sources by web search and carry `[web search — verify]` unless marked
> otherwise.

## 1. Instrument and duty

- **POPIA s. 17:** "A responsible party must maintain the documentation of all processing
  operations under its responsibility as referred to in section 14 or 51 of [PAIA]."
  `[web search — verify]`
- **PAIA s. 51 manual (private bodies), personal-information items** (inserted by POPIA):
  purpose of processing; description of **categories of data subjects and of the information
  or categories of information relating thereto**; recipients or categories of recipients;
  **planned transborder flows**; general description allowing a **preliminary assessment of
  the suitability of the security measures** (CIA-triad formulation). Plus PAIA's own
  machinery: head-of-body and information-officer contact details, the s. 10 Guide reference,
  records lists and request procedures. `[web search — verify]` (sub-paragraph anchors
  UNVERIFIED — cite "s. 51(1) as amended by POPIA", not paragraph letters).
- **Operator asymmetry:** the operator (processor-analog) has **no s. 17 duty** for
  processing done for responsible parties (its duties: authorisation, confidentiality,
  s. 21 contract, breach notice to the responsible party) — but an operator that is itself a
  South African private body needs its **own** s. 51 manual in that capacity.
  `[web search — verify]`
- Regulator: the **Information Regulator** (enforces POPIA and, since 2021-06-30, PAIA).
- Update duty: manuals updated regularly (public bodies at least annually). `[web search — verify]`

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

**There is no exemption.** The historic ministerial exemption for most private bodies (GN
1222) lapsed **2021-12-31** after a final six-month extension; since 2022-01-01 **every
private body — any size, any sector — must have a s. 51 manual**. `[web search — verify]`
Screen consequence: the answer is always "duty applies"; where the GDPR Art. 30(5) screen and
this one are both reported, they can point in opposite directions (a qualifying EU SME with a
South African presence keeps the SA manual regardless). Say so in the delivery summary.

## 3. Content crosswalk and field notes

| Spine field | South Africa note |
|---|---|
| `purposes`, `data_subjects`, `data_categories`, `recipients` | Statutory manual items — spine-covered. **Juristic persons are data subjects** under POPIA: include companies/trusts in `data_subjects` where processed. `[web search — verify]` |
| `transfers` | "Planned transborder flows" — destinations; the s. 72 ground is not a manual item but record it (voluntary) to evidence lawfulness. |
| `retention` | **Not a manual item** (retention is POPIA's own s. 14 condition) — the spine treats it as mandatory; record it anyway, it simply does not surface in the manual. |
| `toms` | The manual's security description is explicitly written for a **preliminary suitability assessment by the public** — keep it general; details stay in the ISMS. |
| `entity.dpo` | Maps to the **information officer** (default: the head of the body) — a POPIA-mandatory role that must be **registered with the Information Regulator**; record `{name, email}`, never `none`. `[web search — verify]` |
| Granularity | Manuals are typically organisation-level tables, not per-activity records — the spine register over-satisfies and the manual sections derive from it. |

## 4. Transfers and mechanism vocabulary

**POPIA s. 72** is its own closed list — **no adequacy list, no SCC regime, no Art. 49
analog**; GDPR slugs do not name these grounds. Record the SA-leg ground in `docs` and keep
the slug `unknown` unless an EU/UK leg applies:

- (a) recipient subject to **law, binding corporate rules or binding agreement** providing
  adequate protection (substantially similar processing conditions **including for juristic
  persons** + onward-transfer restrictions) — adequacy is **self-assessed per recipient**;
- (b) data subject **consents**; (c) **contract necessity** (subject–party); (d) contract in
  the data subject's interest (responsible party–third party); (e) data subject's **benefit**
  where consent is impracticable and would likely be given.
  All `[web search — verify]`.

## 5. Production posture

The manual is **published**: on the body's website (if any) and available at its principal
place of business / on request; provided to the Information Regulator on request — no routine
filing. `[web search — verify]` **Effect on rendering:** for a za-popia run the record's
content must be written for publication — categories of recipients rather than named vendors
where naming is commercially sensitive (the vendors registry's names feed the internal
register; the manual view may generalise). Sanctions: PAIA s. 90 — wilful/grossly negligent
s. 51 failure is an offence (fine or up to 2 years); POPIA enforcement runs through
enforcement notices (non-compliance an offence; administrative fines up to R10M for
fine-bearing offences). `[web search — verify]`

## 6. Divergence that changes the record

| Area | GDPR spine | POPIA/PAIA | Effect on the register |
|---|---|---|---|
| Posture | Internal, regulator-only (Art. 30(4)) | **Public manual** on the website | Publication-ready content; generalise sensitive vendor names in the manual view |
| SME relief | Art. 30(5) | None since 2022-01-01 | Screen answer always "applies"; report divergence from the GDPR screen |
| Retention field | Art. 30(1)(f) | Not a manual item | Record on the spine; omit from a manual-view rendering |
| Processor record | Art. 30(2) | No operator record of controllers' processing (own manual instead) | Never present an SA operator record as s. 17-based |
| Data subjects | Natural persons | **Juristic persons included** | `data_subjects` may name legal entities |
| Transfer vocabulary | Art. 45/46/49 slugs | s. 72 grounds (self-assessed adequacy, BCRs, binding agreement, consent, contract, benefit) | SA ground in `docs`; slug `unknown` on a pure SA leg |

## 7. Source notes

- POPIA s. 17; PAIA s. 51 items as amended; operator provisions (ss. 20–21) — popia.co.za
  section texts (surfaced in search), Michalsons, Fasken, SAICA. `[web search — verify]`
  (2026-08-19).
- Exemption lapse (GN 1222 → final extension → none since 2022-01-01) — ENSafrica, SAICA,
  Werksmans, Bass Gordon. `[web search — verify]`
- s. 72 transfer grounds incl. juristic-person condition — popia.co.za s. 72, ACC
  cross-border paper, CMS. `[web search — verify]`
- Publication + no-filing posture; Information Regulator PAIA takeover (2021-06-30);
  PAIA s. 90 offence; POPIA ss. 95/103/109 enforcement chain — Werksmans, FWB Law,
  accesstoinformation.co.za; exact enforcement-chain section numbers UNVERIFIED.
- Information-officer registration portal details: UNVERIFIED.
- s. 14(1) public-body sub-paragraph anchors: UNVERIFIED — cite the section, not letters.
