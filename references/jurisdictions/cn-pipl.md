# China PIPL — event-driven processing records (no Art. 30 analog)

**Regime code:** `cn-pipl` (overlay on the GDPR spine). The Personal Information Protection Law
(in force 2021-11-01) contains **no general register-of-processing duty** — China's records
obligations are **event-driven**: impact-assessment reports and handling records for specific
triggering activities, sharing/entrustment records, and transfer filings. A GDPR-spine register
over-satisfies and *organises* those duties, but this module exists precisely so the delivery
summary never claims a statutory RoPA mandate that does not exist. Read it before intake and
again before delivery on any run declaring `cn-pipl`.

> **Sourcing status (2026-08-19):** official texts (npc.gov.cn, cac.gov.cn, en.moj.gov.cn)
> could not be fetched from this environment; every anchor below was corroborated across two or
> more independent secondary sources by web search and carries `[web search — verify]` unless
> marked otherwise. **Volatility banner:** the CAC's implementing programme is active
> (certification measures effective 2026-01-01; small-handler Provisions effective 2026-09-01; FTZ
> negative lists evolving) — re-check before reliance.

## 1. Instrument and duty

- **Duty-bearer vocabulary:** "personal information handler" (个人信息处理者) ≈ controller;
  "entrusted party" ≈ processor. Regulator: **Cyberspace Administration of China (CAC)** as
  coordinator (PIPL Art. 60). `[web search — verify]`
- **PIPL Arts. 55–56:** a personal information protection impact assessment (**PIPIA**) is
  mandatory before: sensitive-PI processing; automated decision-making; entrusting processing;
  providing PI to another handler; public disclosure; cross-border transfer; other high-impact
  activities. **PIPIA reports and the related handling records must be kept at least 3 years**
  — the PIPL's de facto records duty, per triggering activity. `[web search — verify]`
- **Network Data Security Management Regulations (State Council, in force 2025-01-01), Art. 12:**
  providing PI to another handler or entrusting processing requires a contract on purpose,
  method, scope and security duties, **with records of the provision/entrustment kept at least
  3 years**. `[web search — verify]`
- **PIPL Art. 51:** internal management systems, categorised data management, technical
  measures, access controls, training, incident plans — the hook for inventory practice, but
  no register mandate. `[web search — verify]`
- **Compliance audits** (CAC Measures, in force 2025-05-01): handlers processing PI of >10M
  individuals must self-audit at least every 2 years — audits presuppose a documented
  processing inventory. `[web search — verify]`

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

There is **no small-entity exemption**, but **small handlers get simplified measures since
2026-09-01** (CAC and Ministry of Public Security Order No. 25). A small handler processes the PI
of fewer than 100,000 individuals (Art. 2). `[official publication]` (cac.gov.cn, Arts. 2, 10, 13,
14, 22 read 2026-12-31)

- **PIPIA:** may use the short annexed form, **kept at least 3 years** (Art. 14).
- **Compliance audit:** self-check form at least once every 5 years, kept at least 5 years (Art. 13).
- **Transfers:** Art. 10 lists exemptions from the security assessment, standard contract and
  certification. Important data is excluded; notice and separate consent still apply.

Other thresholds run the other way (extra duties for
volume: DPO designation above a CAC-set volume, large-platform duties, the >10M audit duty).
Screen consequence: never report a Chinese exemption; report whether the
simplified measures are available, and which **event-driven
duties bite** for the recorded activities (PIPIA triggers, sharing/entrustment records,
transfer mechanism band) and whether the volume thresholds are approached. The screen's
variable is **data-subject volume, never employee count**. `[web search — verify]`

## 3. Content crosswalk and field notes

| Spine field | China note |
|---|---|
| `purposes`, `data_categories` | PIPIA reports must analyse lawfulness/necessity of purpose and method — the record's facts feed the assessment, but the assessment conclusions stay in the PIPIA (mirror of the `dpia_ref` trim rule). |
| `data_categories` special flags | Sensitive PI (敏感个人信息) is its own defined class (biometrics, medical, financial, whereabouts, minors under 14 — broader than Art. 9 in places); keep the spine's `art9` flag and say in `special_category_basis` when a category is sensitive only under PIPL. **Separate consent** status is a Chinese record fact with no Art. 30 analog — record it in `docs`/notes. `[web search — verify]` |
| `recipients` | Each provision to another handler is a recordable **event** (Art. 12 NDSMR): purpose, method, scope, recipient, retention — the register's recipient + transfer entries carry these facts; keep dates in `docs`. |
| `retention` | PIPIA reports/handling records: **≥3 years** own-retention. The register itself should note record-keeping clocks in `docs` — Art. 30 has no analog. |
| `dpia_ref` | Maps to the PIPIA. The 3-year retention clock runs from the assessment. |

## 4. Transfers and mechanism vocabulary

GDPR mechanism slugs do **not** name Chinese instruments — record the China-leg instrument in
`docs` and keep the slug `unknown` unless an EU/UK leg genuinely rests on an EU instrument:

- **CAC security assessment** (mandatory band: important data; PI >1M individuals; sensitive
  PI >10k/year; CIIOs — result valid 3 years). `[web search — verify]`
- **CAC standard contract** (band: PI 100k–1M or sensitive PI <10k; **filed with provincial
  CAC within 10 working days** of taking effect, with the PIPIA). `[web search — verify]`
- **Certification** (new Measures effective 2026-01-01). `[web search — verify]`
- **2024 Provisions relaxations:** no mechanism needed below 100k non-sensitive PI/year;
  exemptions for contract-necessity, HR data, emergencies; **FTZ negative lists**.
  `[web search — verify]`
- PIPL Art. 39: separate consent + notice naming the overseas recipient, purpose, method,
  categories and how rights are exercised against the recipient — record the recipient's
  identity per transfer, not only the destination. `[web search — verify]`

## 5. Production posture

PIPIA reports and handling records are **internal, produced on demand**; standard contracts
are **filed**; security assessments are **pre-approved**. Penalties (PIPL Art. 66): up to
RMB 1M ordinary; grave violations up to **RMB 50M or 5% of prior-year turnover**, plus
personal fines and disqualification of responsible individuals — both entity and individuals
are exposed, worth one line in the delivery summary. `[web search — verify]`

## 6. Divergence that changes the record

| Area | GDPR spine | PIPL | Effect on the register |
|---|---|---|---|
| Register duty | Art. 30 mandate | None — event-driven records | Delivery summary must say the register is voluntary organisation of mandated event records, never "the Chinese RoPA" |
| Record retention | No floor | ≥3 years (PIPIA, sharing records) | Keep record dates; the register YAML's history matters |
| Small-entity relief | Art. 30(5) | No exemption; simplified measures below 100,000 individuals (Order No. 25); duties scale UP with volume | Screen reports volume-band exposure instead |
| Transfer instruments | Art. 45/46/49 slugs | Assessment / standard contract / certification + volume bands + FTZ lists | China-leg instrument in `docs`; slug stays `unknown` |
| Consent | Not an Art. 30 item | Separate-consent status is a record fact | Note per activity where sensitive PI / transfers / sharing occur |

## 7. Source notes

- PIPL (2021-11-01), Arts. 38–40, 51, 55–56, 60, 66 — corroborated via Hunton, Bloomberg Law,
  IAPP, Gibson Dunn, China Law Translate listings. `[web search — verify]` (2026-08-19).
- Network Data Security Management Regulations (in force 2025-01-01), Art. 12 — China
  Briefing, DLA Piper, JunHe, official MOJ translation located but not fetched.
  `[web search — verify]`
- CAC compliance-audit Measures (2025-05-01, >10M / 2 years) — DLA Piper, Mayer Brown, KWM.
  `[web search — verify]`
- 2024 Provisions on Promoting and Regulating Cross-Border Data Flows; 2023 standard-contract
  Measures (10-working-day filing); 2022 security-assessment Measures; certification Measures
  effective 2026-01-01 — White & Case, Covington, Freshfields, Arnold & Porter.
  `[web search — verify]`
- CAC DPO-designation volume threshold: UNVERIFIED — do not state a number.
- Sibling grounding: the dpia-generator's China module (where present) carries the PIPIA
  assessment side; this module carries only what the register must say.
