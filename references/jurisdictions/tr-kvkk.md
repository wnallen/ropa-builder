# Türkiye KVKK — VERBIS registration + processing inventory (Art. 16)

**Regime code:** `tr-kvkk` (overlay on the GDPR spine). Law No. 6698 (KVKK, 2016) Art. 16
creates the **Data Controllers' Registry (VERBIS)** — a **public registration duty, not an
internal record**: controllers file categorical declarations *before processing begins*, drawn
from an internal **personal data processing inventory** the Registry Regulation requires. The
GDPR-spine register maps naturally onto the inventory layer; the VERBIS declaration is an
aggregated, published view of it. Read this module before intake and again before delivery on
any run declaring `tr-kvkk`.

> **Sourcing status (2026-08-19):** kvkk.gov.tr could not be fetched from this environment;
> anchors below were corroborated across multiple independent secondary sources by web search
> and carry `[web search — verify]` unless marked otherwise. **Volatility banner:** exemption
> thresholds and fine bands are Board-set and move annually (threshold decisions 2023/1154 and
> 2025/1572; 2026 revaluation) — re-check amounts before reliance.

## 1. Instrument and duty

- **KVKK Art. 16:** controllers register with VERBIS before processing, unless Board-exempted.
  **Controllers only** — there is no processor registration and no Art. 30(2) analog.
  Foreign controllers register via a Turkish representative. `[web search — verify]`
- **Registry Regulation (OG 2017-12-30 No. 30286):** the VERBIS notification is prepared from a
  **processing inventory** (purposes, legal bases, data categories, recipient groups,
  retention); the **Deletion, Destruction or Anonymization Regulation** (OG 2017-10-28) ties
  the inventory to a mandatory **retention and destruction policy** for registrants.
  `[web search — verify]`
- **Law 7499 (2024-03-12, effective 2024-06-01)** amended Arts. 6, 9 and 18 — the transfer
  regime below is the amended one. `[web search — verify]`
- Regulator: **Kişisel Verileri Koruma Kurumu** (Authority); decisions by the Board (Kurul).

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

Board-set, **re-assessed annually** — screen on the current thresholds, never from memory:

- Exempt when **annual employees < 50 AND annual balance sheet < TRY 100M** (threshold raised
  by Board Decision 2023/1154), *provided the main activity is not processing special-category
  data*. `[web search — verify]`
- **Board Decision 2025/2393** (25 December 2025): both criteria are
  cumulative only for controllers that keep books on the balance-sheet basis. For all others, only
  the employee count applies. `[web search — verify]`
- **Board Decision 2025/1572** (OG 2025-10-01): even sensitive-data-main-activity controllers
  are exempt below **10 employees AND TRY 10M balance sheet**. `[web search — verify]`
- Categorical exemptions (Decision 2018/32 as expanded): wholly non-automated processing,
  notaries, lawyers, CPAs, mediators, political parties, associations/foundations/unions (for
  member/employee/donor data within statutory purpose). `[web search — verify]`
- **Exemption lifts only the registration** — lawfulness, notices, security, rights and
  retention duties persist, and the inventory remains the practical foundation (a formal
  inventory duty for exempt controllers is UNVERIFIED — keep the register anyway, per the
  spine's accountability default).
- Divergence from Art. 30(5): the screen is employee-count **plus balance sheet**, with a
  sensitive-data main-activity carve-in and profession-based categories the GDPR lacks.

## 3. Content crosswalk and field notes

| Spine field | Türkiye note |
|---|---|
| `entity.representative` | Foreign controllers: the VERBIS representative is mandatory — record `{name, contact}`, never `not_required`. `[web search — verify]` |
| `purposes` + `retention` | VERBIS declares a **maximum retention period per purpose** — a mandatory public field where Art. 30(1)(f) says "where possible". A spine entry whose retention is `unknown` cannot be filed; flag it as blocking for the VERBIS leg in the delivery summary. `[web search — verify]` |
| `lawful_basis` | Lives in the internal inventory mapped per purpose (Arts. 5/6 KVKK vocabulary, not transplanted GDPR labels) — record it in the spine's voluntary field for tr-kvkk entries. |
| `toms` | Declared to VERBIS from the Authority's standardised measure checklist — the spine's free-text `toms` should reference which checklist items are declared. `[web search — verify]` |
| `transfers` | VERBIS declares data envisaged for transfer abroad including destination countries. |

## 4. Transfers and mechanism vocabulary

Amended **Art. 9** (effective 2024-06-01; old consent-gateway regime ended 2024-09-01) —
GDPR slugs do not name these instruments; record the Türkiye-leg instrument in `docs`:

- **Board adequacy decisions** (country, sector or organisation level; 4-year review).
- **Appropriate safeguards:** Board-published **standard contract** — signed as-is and
  **notified to the Authority within 5 business days** (controller or processor; missed
  notification is separately fined under Art. 18(1)(d)); Board-approved **binding corporate
  rules**; authorised **written undertakings**; public-institution arrangements.
- **Incidental-transfer derogations** for non-repetitive cases.
  All `[web search — verify]`.
- Record per transfer: instrument + **notification/approval date and status** in `docs` — the
  filing clock is a record fact the spine has no field for.

## 5. Production posture

**VERBIS is public**: anyone can query controller identity, purposes, subject groups,
data/recipient categories, foreign transfers, retention periods and declared measures. Filing
deadlines: before processing; newly-obliged controllers within 30 days; **changes within
7 days**. Fines (Art. 18(1)(ç), 2026 band): **TRY 341,809 – 17,092,242** for
registration/notification breaches, revalued annually — cite the band's year when reporting.
`[web search — verify]` The spine's rendered record is *not* the VERBIS filing: it remains the
internal producible record; the filing payload is derived from it.

## 6. Divergence that changes the record

| Area | GDPR spine | KVKK/VERBIS | Effect on the register |
|---|---|---|---|
| Posture | Internal, produced on demand (Art. 30(4)) | Public registration before processing, 7-day change clock | Delivery summary must state filing status and any unfiled changes |
| Retention | "Where possible", internal | Per-purpose maxima, declared publicly | `retention: unknown` blocks the VERBIS leg |
| Processor record | Art. 30(2) | None (processors appear as recipients; they do carry the standard-contract notification duty) | Never generate a Türkiye processor filing |
| SME relief | Art. 30(5), narrow | Employee + balance-sheet thresholds, Board-movable; categorical professions | Screen against the current Board decisions, state the decision numbers |
| Layers | One register | Inventory (internal, with bases + destruction methods) ≠ VERBIS (aggregated, public) | The spine register ≈ the inventory; the filing is derived |

## 7. Source notes

- KVKK Art. 16; Registry Regulation (OG 30286, 2017-12-30); Deletion Regulation (OG 30224,
  2017-10-28) — corroborated via Gün+Partners, CottGroup, Esin, CMS. `[web search — verify]`
  (2026-08-19). Registry Regulation's content-article number: UNVERIFIED — cite the
  Regulation, not an article number.
- Thresholds: Board Decisions 2023/1154 (TRY 100M) and 2025/1572 (10 employees / TRY 10M,
  sensitive-data controllers) — CMS, Pekin, Mondaq cluster. `[web search — verify]`
- Law 7499 transfer regime + 5-business-day standard-contract notification; Art. 18 fine
  bands (2026: TRY 341,809–17,092,242) — Norton Rose, Esin, CottGroup, Esenyel.
  `[web search — verify]`
- 2026 filing-deadline extension for FY2025 threshold-crossers (Board Decision 2026/1026,
  to 2026-06-05) — CottGroup, Pekin. `[web search — verify]`
- Official English texts to fetch when reachable: kvkk.gov.tr "By-Law On Data Controllers
  Registry"; the Authority's VERBIS query portal.
