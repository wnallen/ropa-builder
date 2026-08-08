# Guidance Register

Sources this skill's rules derive from. Tags per house convention:
`[web search — verify]` = corroborated via secondary reporting + official EDPB/ICO pages at build
time (2026-08-08), primary PDF not fully fetched; re-verify before quoting verbatim in advice.
Where a rule below conflicts with a newer instrument, the newer instrument governs — update this
file and the rule together.

## WP29 Position Paper on Art. 30(5) derogations (19 April 2018; EDPB-endorsed) — [web search — verify]

- The three exception categories in Art. 30(5) are **alternative ("or")** — any one alone triggers
  the record-keeping duty for a sub-250-employee organisation: (i) processing likely to result in a
  risk (not only a high risk) to rights and freedoms, (ii) non-occasional processing, (iii) Art. 9
  special-category or Art. 10 criminal-conviction data.
- **"Occasional"** means not carried out regularly, occurring outside the regular course of business
  or activity of the controller or processor. Core-business processing is never occasional.
- Where an exception bites, the duty is **limited to the triggering processing activities** — the
  rest may be omitted by a qualifying SME.
- WP29 nonetheless **encourages** all organisations to keep records as an accountability tool.
- Skill consequence: the Step 1 Art. 30(5) screen states these tests; for any sustained SaaS or
  business processing the derogation fails on (ii) alone, usually also (iii).

## EDPB Guidelines 2/2018 on Art. 49 derogations (adopted 25 May 2018) — [web search — verify]

- Derogations are **interpreted restrictively**; the exception must not become the rule. Best
  practice is the layered approach: Art. 45 adequacy first, Art. 46 safeguards second, Art. 49 last.
- Recital 111's "occasional" limit (contract and legal-claims derogations) and the general nature of
  derogations mean transfers must be **occasional and not repetitive** — transfers regularly
  occurring within a stable relationship are systematic and repeated, exceeding "occasional", and
  granting a third-country importer general direct database access cannot rest on a derogation.
- Skill consequence: the validator emits a **counsel-side warning** (never an error, never rendered
  into the producible record) whenever a transfer relies on an `art49-*` mechanism, so a stable
  vendor relationship parked on a derogation gets challenged instead of quietly recorded.

## EDPB Guidelines 05/2021 v2.0 on the interplay of Art. 3 and Chapter V (final 14 February 2023) — [web search — verify]

- Three **cumulative** criteria make a processing a "transfer": (1) an exporter subject to the GDPR
  for the processing; (2) the exporter discloses or otherwise makes the data available to another
  controller, joint controller or processor (the importer); (3) the importer is in a third country
  or is an international organisation — whether or not itself subject to the GDPR.
- **Remote access from a third country and storage in a third-country cloud satisfy criterion (2)**;
  disclosure made directly by the data subject on their own initiative does not; purely internal
  flows within one controller (e.g. an employee travelling abroad who is an integral part of the
  EU controller) are not a transfer — though Art. 32 security duties still apply to them.
- Skill consequence: `recipients[].third_country` and the transfer-coherence gate are applied on
  this definition — a vendor with remote read access is a third-country recipient even if no data
  is "sent"; the schema notes say so.

## ICO accountability framework / documentation guidance (UK GDPR) — [web search — verify]

- Good-practice RoPA content beyond the Art. 30 minimum: the **lawful basis and the reasons for it**,
  the **source of the personal data**, the DPA 2018 **Schedule 1 condition** where special-category
  or criminal-offence data is processed, and **links** to related documentation (contracts, consent
  records, retention schedules) rather than duplicating them.
- Records must be kept **up to date** via data-mapping with assigned owners and a review cadence.
- Skill consequence: optional `lawful_basis` and `data_source` fields render when present, labelled
  voluntary; `special_category_basis` should cite the DPA 2018 Sch. 1 condition where `uk-gdpr` is
  declared; link-out beats copy-in (the `docs` fields carry references, not documents).
