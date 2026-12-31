# Switzerland revFADP — Verzeichnis der Bearbeitungstätigkeiten (Art. 12)

**Regime code:** `ch-fadp` (overlay on the GDPR spine; the closest non-EU fit). The revised
Federal Act on Data Protection (SR 235.1, in force 2023-09-01) requires a register of processing
activities whose content mirrors Art. 30 closely; the GDPR-spine field set satisfies it. This
module carries the Swiss deltas — above all an **exemption regime materially broader than
Art. 30(5)** and a **different adequacy list**. Read it before intake and again before delivery
on any run declaring `ch-fadp`.

> **Sourcing status (2026-08-10):** fedlex.admin.ch historically returns HTTP 403 to the fetch
> tool. A web-search corroboration pass confirmed the Art. 12 register duty, the Ordinance
> (DPO/OPDA) Art. 24 sub-250-employee exemption and its low-risk condition, and the Swiss–US DPF
> adequacy (Federal Council decision 2024-08-14, effective 2024-09-15, US added to Annex 1 of the
> Ordinance for certified importers) — those carry `[web search — verify]`. Article-level content
> enumerations below are `[model knowledge — verify]` until fetched. (fedlex.admin.ch, FADP Arts. 5, 10, 12, 14 to 16 and DPO Arts. 8 and 24 read 2026-12-31)

## 1. Instrument and duty

- **revFADP Art. 12:** the controller **and the processor** each maintain a register of their
  processing activities. `[official publication]` (fedlex.admin.ch, Art. 12 read 2026-12-31)
- Content (controller): identity; purpose; categories of data subjects and of processed personal
  data; categories of recipients; retention period or criteria where possible; a general
  description of security measures where possible; and for cross-border disclosure, the state and
  the safeguards relied on. Processor content is the reduced analog. `[official publication]` (fedlex.admin.ch, Art. 12 read 2026-12-31)
  — in any event fully covered by the GDPR-spine field set; **produce the full spine.**
- Federal bodies additionally report their registers to the **FDPIC**, which publishes them —
  private-sector registers are not filed. `[model knowledge — verify]`
- Regulator: **Federal Data Protection and Information Commissioner (FDPIC)**.

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

**Ordinance to the FADP (DPO/OPDA) Art. 24:** companies and other private-law organisations with
**fewer than 250 employees** are exempt from the register duty **provided the processing carries
a low risk** of harm to data subjects — risk is not low where sensitive data is processed **on a
large scale** or high-risk profiling is carried out. `[official publication]` (fedlex.admin.ch, DPO Art. 24 read 2026-12-31). Divergences from the WP29 Art. 30(5) reading that change the screen's answer:

- **No "non-occasional" trigger.** Sustained core-business processing defeats the GDPR
  derogation on its own; in Switzerland it does not — only the risk profile matters.
- **Sensitive data defeats the exemption only at scale**, where any Art. 9/10 processing defeats
  Art. 30(5).
- Screen consequence: a Swiss-only SME can be **genuinely exempt** where the GDPR derogation
  would fail. State the conclusion in the delivery summary (never in the record); keeping the
  register remains the recommended accountability practice either way, and any EU/UK scope in the
  same register reinstates the Art. 30 duty in full.

## 3. Content crosswalk and field notes

| Spine field | Swiss note |
|---|---|
| `entity.dpo` | Maps to the **data protection advisor (Art. 10)** — **voluntary** for private controllers; `none` is a lawful, normal value and needs no justification note. (Appointing and consulting the advisor also unlocks the Art. 23(4) FDPIC-consultation alternative on the DPIA side — cite it in `dpia_ref` context, not in this record.) |
| `entity.representative` | **Art. 14:** private controllers abroad meeting the thresholds designate a Swiss representative; the representative keeps a register of processing activities (Art. 15). `[official publication]` (fedlex.admin.ch, Arts. 14 and 15 read 2026-12-31) For Swiss-established entities: `not_required`. |
| `data_categories` special flags | Keep the spine's `art9`/`art10` vocabulary; the Swiss sensitive-data list differs — it adds trade-union views, administrative and criminal proceedings and sanctions, and social-assistance measures. `[web search — verify]` (via the dpia-generator module). Where a category is sensitive only under Swiss law, flag it `art9` and say why in `special_category_basis`. |
| `retention`, `toms` | Art. 12 asks for these "where possible" — the spine treats them as mandatory; record them (or explicit `unknown`), never omit on the Swiss relaxation. |

## 4. Transfers and mechanism vocabulary

- The **Federal Council's adequacy list (Annex 1 to the Ordinance)** governs — not the EU's
  Art. 45 decisions. `[official publication]` (fedlex.admin.ch, DPO Art. 8 read 2026-12-31)
- **`dpf` on a Swiss leg means the Swiss–US Data Privacy Framework**: US adequacy for certified
  importers, Federal Council decision 2024-08-14, effective 2024-09-15. Verify the importer's
  certification covers the **Swiss** DPF extension, not only the EU–US framework, and note it in
  `docs`. `[web search — verify]`
- `sccs`: EU SCCs are usable with the Swiss amendments recognized by the FDPIC — name the Swiss
  amendment set in `docs`. `[web search — verify]` (via the dpia-generator module.)
- `idta` / `uk-addendum` have **no Swiss meaning**; a Swiss leg resting on them alone is an open
  question — use `mechanism: unknown` for that leg.

## 5. Production posture

No filing and no consultation attaches to the private-sector register; the FDPIC can demand
information in an investigation. Sanctions under the revFADP are **personal** — fines up to
CHF 250,000 target the responsible individual, not the undertaking — which changes who inside the
client cares about register completeness; worth one line in the delivery summary. UNVERIFIED.
There is no in-house counsel privilege in Switzerland; this record is factual and producible by
design, so nothing changes for it — but keep counsel-side warnings (validator output, delivery
summary) out of anything forwarded with the record.

## 6. Divergence that changes the record

| Area | GDPR spine | revFADP | Effect on the register |
|---|---|---|---|
| SME relief | Art. 30(5), narrow (WP29: alternative triggers, "occasional" ≈ never for core business) | <250 employees + low risk (DPO Art. 24); defeated only by large-scale sensitive data / high-risk profiling | Screen answer can genuinely differ — state per-regime conclusions in the delivery summary |
| Adequacy | EU Art. 45 list | Federal Council Annex 1 list, incl. Swiss–US DPF since 2024-09-15 | Verify each destination against the Swiss list; `dpf` needs Swiss-extension certification |
| DPO | Art. 37 GDPR designation tests | Art. 10 advisor, voluntary | `dpo: none` lawful without justification |
| Register publicity | Never filed | Federal bodies' registers reported to and published by the FDPIC | Public-sector Swiss clients: the record is publication-bound — keep it strictly factual |

## 7. Source notes

- revFADP (SR 235.1, in force 2023-09-01), Art. 12 — fedlex.admin.ch (DE/FR/IT authentic; EN
  courtesy). `[web search — verify]` (register duty corroborated 2026-08-10; fetch for verbatim
  content enumeration).
- Ordinance to the FADP (DPO/OPDA) Art. 24 — exemption mechanics. `[official publication]` (fedlex.admin.ch, DPO Art. 24 read 2026-12-31)
- Swiss–US DPF adequacy — Federal Council decision 2024-08-14, effective 2024-09-15, Annex 1
  amendment. `[web search — verify]` (corroborated 2026-08-10).
- FDPIC guidance — edoeb.admin.ch. UNVERIFIED.
- Sibling grounding: the dpia-generator skill's `references/jurisdictions/switzerland-fadp.md`
  (DPIA module) carries the Art. 22/23 assessment side, the sensitive-data list delta and the
  no-in-house-privilege posture this module inherits.
