# Thailand PDPA — records of processing activities (ss. 39–40)

**Regime code:** `th-pdpa` (overlay on the GDPR spine). The Personal Data Protection Act
B.E. 2562 (2019, fully in force 2022-06-01) is Thailand's close Art. 30 analog: **s. 39**
(controller record) and **s. 40(3)** (processor record, detailed by the 2022 PDPC processor-
records notification). Two structural deltas drive this module: the Thai record is **part
static register, part operational log** (rejected data-subject requests must be recorded with
reasons), and it is **inspectable by data subjects**, not only the regulator. Read this module
before intake and again before delivery on any run declaring `th-pdpa`.

> **Sourcing status (2026-08-19):** official texts (PDPC/MDES, Krisdika translation) could not
> be fetched from this environment; anchors below were corroborated across multiple
> independent secondary sources by web search and carry `[web search — verify]` unless marked
> otherwise. Item numbering inside s. 39 is a reconstruction — cite the section, not item
> numbers, until the translation is fetched.

## 1. Instrument and duty

- **s. 39 (controller):** written or electronic record covering at least: the personal data
  collected; purpose of collection per category; controller details; retention period; access
  rights and methods (and conditions on who may access); uses/disclosures exempt from consent
  (ss. 24/26 grounds); **rejections of data-subject requests or objections with reasons**
  (cross-referenced by s. 34); security measures per s. 37(1). Must be **readily accessible
  for inspection by the data subject and by the PDPC Office** on request. `[web search — verify]`
- **s. 40(3) + PDPC processor-records notification (effective 2022-12-17):** processor record:
  processor details; each controller's details; DPO details if any; categories of processing
  with data list and objectives; **categories of cross-border recipients**; security-measure
  description. `[web search — verify]`
- Regulator: **Personal Data Protection Committee (PDPC)** and its Office; fines imposed by an
  Expert Committee.

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

**Small-organisation exemption** (s. 39 final para + two PDPC notifications of 26 December 2024,
gazetted 8 January 2025). The controller notification took effect on 8 April 2025 and replaced the
earlier one. The processor notification took effect on 9 January 2025. Covered: SMEs per the
ministerial definition (manufacturing ≤200 employees or ≤THB 500M revenue; services/retail
≤100 employees or ≤THB 300M), community/social enterprises, cooperatives, foundations,
associations, religious and not-for-profit bodies, condominium and housing-estate juristic
persons, household businesses, and individual controllers. The exemption **fails** where
processing is likely to pose a risk to rights and freedoms; is **not occasional**; or involves
**s. 26 sensitive data**. One of the two sources read adds a fourth case: the entity must
appoint a DPO. The earlier notification also excluded controllers that must keep traffic data under the Computer
Crimes Act; neither source mentions this for the 2024 text. Check the Gazette text. `[web search — verify]` Divergences that change the screen's answer:

- The screen is **employee- OR revenue-based, per sector** — a revenue-rich micro-headcount
  business can fail it where Art. 30(5) would not ask.
- The disqualifiers mirror the WP29 alternative-triggers reading — sustained core-business
  processing defeats "occasional" here too, so the practical outcome for any real SaaS or
  ongoing business matches the GDPR screen: derogation fails.
- **Even an exempt controller keeps the rejection log** (the s. 39 item on refused requests) —
  the derogation is never total. State this in the delivery summary whenever the exemption is
  reported.
- **Processors are covered too** since 9 January 2025, on the same entity categories and the same
  disqualifiers. `[web search — verify]`

## 3. Content crosswalk and field notes

| Spine field | Thailand note |
|---|---|
| `purposes`, `data_categories`, `retention` | Statutory items — spine-covered. |
| `lawful_basis` | The record lists **consent-exempt grounds relied on** (ss. 24/26) — unlike Art. 30, basis is a record item. Fill the spine's voluntary `lawful_basis` for th-pdpa entries, in PDPA vocabulary. |
| `data_subjects` | Not an express s. 39 item — produce the full spine anyway (over-satisfies). |
| `recipients`, `transfers` | s. 39 has **no express controller-side transfer field**; the processor record requires cross-border recipient categories. Record transfers on the spine regardless — they evidence s. 28/29 lawfulness. |
| `toms` | s. 37(1) security-measure description — spine-covered. |
| (no spine field) | **Rejected-request log**: keep it as a per-activity note in `docs` or a dedicated `dsr-handling` activity (the seed library's `dsr-handling` seed is the natural carrier) — it is a continuing log, not a static row. |

## 4. Transfers and mechanism vocabulary

- **s. 28:** transfer to destinations with **adequate protection** per PDPC criteria, with
  derogations (legal obligation; informed consent; contract necessity; data subject's
  interest; vital interests; substantial public interest). **s. 29:** intra-group
  **PDPC-certified personal-data-protection policy** (BCR-analog), else **appropriate
  safeguards** with enforceable rights. `[web search — verify]`
- **PDPC notifications (gazetted 2023-12-25, in force 2024-03-24)** operationalise both:
  adequacy criteria/determinations; safeguards = **BCRs** (PDPC-submitted), **contractual
  clauses** (ASEAN Model Contractual Clauses and EU-style SCCs cited as usable), and
  certification. `[web search — verify]`
- GDPR slugs map imperfectly: `sccs` on a pure Thai leg means the s. 29 contractual-clauses
  route (name the clause set in `docs`); `bcrs` means the s. 29 policy/BCR route; `adequacy`
  means a PDPC determination, not an EU Art. 45 decision.

## 5. Production posture

Internal record, not filed — but **inspectable by data subjects as well as the PDPC Office**,
so keep the rendered record strictly factual and disclosable (the spine's producible posture
already guarantees this; the wider audience raises the stakes). Administrative fine tiers:
≤THB 1M / ≤THB 3M / ≤THB 5M (ss. 82–84); the exact section mapping for record-keeping
failures is UNVERIFIED — report the tier structure, not a specific figure. Enforcement is
active (first fines 2024). `[web search — verify]`

## 6. Divergence that changes the record

| Area | GDPR spine | Thailand PDPA | Effect on the register |
|---|---|---|---|
| Audience | Supervisory authority (Art. 30(4)) | PDPC Office **and data subjects** | Record must be disclosure-ready; nothing internal-only in it |
| Content | Static register | Static register + **rejection log** with reasons | Continuing log carried in `docs`/`dsr-handling`; survives the SME exemption |
| Lawful basis | Voluntary | Consent-exemption grounds are record items | `lawful_basis` effectively required for th-pdpa entries |
| Transfers | Controller record names destinations/safeguards | No express controller transfer field (processor: recipient categories) | Spine over-satisfies — keep it |
| SME relief | <250 employees, narrow | Employee- or revenue-based per sector, with GDPR-like disqualifiers + residual log duty | Screen per regime; answers can differ from Art. 30(5) |

## 7. Source notes

- PDPA B.E. 2562, ss. 24, 26, 28–29, 34, 37, 39–40, 82–84 — corroborated via Kennedys,
  Tilleke & Gibbins, DFDL, OneTrust, Forvis Mazars. `[web search — verify]` (2026-08-19).
  Item numbering within s. 39: UNVERIFIED — fetch the Krisdika/ICDI translation before citing
  items.
- Processor-records notification B.E. 2565 (effective 2022-12-17) — DFDL, Kennedys.
  `[web search — verify]`
- Small-organisation exemption notifications of 26 December 2024, controllers and processors
  (criteria + disqualifiers + residual rejection-log duty) — LawPlus, Nagashima Ohno & Tsunematsu,
  read 2026-12-31. `[web search — verify]`
- Transfer notifications (gazetted 2023-12-25, in force 2024-03-24; BCRs, model clauses,
  certification) — Clyde & Co, Baker McKenzie, Norton Rose, Linklaters.
  `[web search — verify]`
- Penalty-section mapping for records failures (s. 39→s. 82; s. 40→s. 86): UNVERIFIED — do
  not assert without the Act text.
