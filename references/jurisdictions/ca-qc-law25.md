# Québec Law 25 — governance documentation, no RoPA mandate (P-39.1)

**Regime code:** `ca-qc-law25` (overlay on the GDPR spine). The private-sector Act (CQLR
c. P-39.1, as modernised by Law 25; phased in force 2022–2024) contains **no
register-of-processing mandate**. This module exists so the skill never claims one: the
GDPR-spine register is, for Québec, a **voluntary accountability artifact** that
operationalises the s. 3.2 governance duties and gives the privacy officer the inventory the
s. 3.3/s. 17 assessments presuppose. Québec's one *mandatory* register is different in kind —
the **s. 3.8 confidentiality-incident register**. Read this module before intake and again
before delivery on any run declaring `ca-qc-law25`.

> **Sourcing status (2026-08-19):** legisquebec.gouv.qc.ca and cai.gouv.qc.ca could not be
> fetched from this environment; anchors below were corroborated across multiple independent
> secondary sources by web search and carry `[web search — verify]` unless marked otherwise. (legisquebec.gouv.qc.ca, ss. 3.1 to 3.8, 8.2, 17, 23 and 90.12 read 2026-12-31)

## 1. Instrument and duty

- **No Art. 30 analog.** The documentation duties are: `[official publication]` (legisquebec.gouv.qc.ca, ss. 3.1 to 3.8 and 8.2 and the incident regulation read 2026-12-31)
  - **s. 3.1 — person in charge of the protection of personal information**: by default the
    person with highest authority (CEO); delegable **in writing**; **title and contact
    information published on the website**.
  - **s. 3.2 — governance policies and practices**: framework for keeping and destruction;
    defined roles and responsibilities across the information life cycle; complaint-handling
    process; proportionate to the enterprise's activities; approved by the person in charge;
    **detailed information published in simple, clear terms on the website**.
  - **s. 3.3 — privacy impact assessment** for any acquisition, development or redesign
    project involving personal information; proportionate; the person in charge consulted
    from the outset.
  - **ss. 3.5–3.8 — confidentiality incidents**: mitigation; CAI + affected-person
    notification on risk of serious injury; and the **incident register** (s. 3.8) covering
    ALL incidents, reportable or not — copy to the **CAI on request**. Regulation-mandated
    entry content (description of the information, circumstances, dates, persons affected,
    risk-of-serious-injury assessment elements, notification dates, mitigation measures);
    entries kept **5 years** from awareness.
  - **s. 8.2 — confidentiality policy** published in clear language when collecting by
    technological means, with notice of each amendment.
- Regulator: **Commission d'accès à l'information (CAI)**.

## 2. Derogation screen (replaces the Art. 30(5) screen for this regime)

**No size screen exists in either direction**: Law 25 binds every enterprise, with
**proportionality** (ss. 3.2/3.3) modulating depth, never applicability. The screen's honest
answer for Québec is therefore: *"no register duty to be exempted from; the documentation
duties (policies, PIAs, incident register, publications) bind at every size."* Report it that
way — never report a Québec derogation, and never report a Québec register mandate.
`[official publication]` (legisquebec.gouv.qc.ca, ss. 3.1 to 3.8 read 2026-12-31)

## 3. Content crosswalk and field notes

| Spine field | Québec note |
|---|---|
| Whole register | Voluntary for Québec — frame as the inventory behind s. 3.2 governance and the input to s. 3.3/s. 17 assessments. Never render a Québec-mandate claim into the record. |
| `retention` | s. 3.2 requires a keeping/destruction **framework**; s. 23 requires destruction or anonymisation once purposes are achieved — the spine's `retention` rows evidence the framework. |
| `entity.dpo` | Maps to the **person in charge** (universal, defaults to the CEO, delegation in writing) — record `{name, email}` plus a `docs` note of the delegation; `none` is never lawful here, unlike the GDPR DPO tests. |
| `toms` | s. 3.2 roles/life-cycle governance ≈ organisational measures — spine-covered. |
| `dpia_ref` | Maps to the s. 3.3 PIA (and the s. 17 transfer assessment, §4). Existence-only citation, per the spine's trim rule. |
| (no spine field) | **Incident register** (s. 3.8): out of scope for this skill's producible record — do not fold incidents into the RoPA; note in the delivery summary that it is the *mandatory* Québec register, kept separately with 5-year entries. |

## 4. Transfers and mechanism vocabulary

**s. 17:** before communicating personal information **outside Québec** (including other
Canadian provinces, and including remote access by an out-of-province provider), the
enterprise must assess: sensitivity; purposes; protection measures **including contractual
ones**; and the **legal framework of the receiving State** — proceeding only if the
assessment establishes **adequate protection**, and the communication **must be the subject
of a written agreement** reflecting the assessment. `[web search — verify]`

- **No adequacy list, no SCC catalogue** — assessment is per-transfer. GDPR slugs do not name
  Québec instruments: on a pure Québec leg keep `mechanism: unknown` and record in `docs` the
  s. 17 assessment date + written-agreement reference. The per-transfer `docs` field is the
  load-bearing field for this regime.
- The transfer trigger is **broader than Chapter V**: leaving Québec (not the EEA) counts —
  an activity with a Toronto processor has a Québec transfer fact and no GDPR one. Record it
  as a transfer entry with the destination and a `docs` note scoping it to `ca-qc-law25`.

## 5. Production posture

**Published:** person-in-charge title/contact (s. 3.1), governance-policy information
(s. 3.2), confidentiality policy (s. 8.2). **On request:** the incident register (to the
CAI). **Nothing routinely filed.** The spine's rendered record is internal working product
for Québec — producible, but answering no statutory production duty. Penalties are severe and
attach to the substantive duties: administrative monetary penalties up to the greater of
**CAD 10M or 2% of worldwide turnover**; penal fines up to the greater of **CAD 25M or 4%**.
`[official publication]` (legisquebec.gouv.qc.ca, penalty and offence sections read 2026-12-31)

## 6. Divergence that changes the record

| Area | GDPR spine | Québec Law 25 | Effect on the register |
|---|---|---|---|
| Register duty | Art. 30 mandate | None — voluntary artifact | Delivery summary must say so; never render a Québec-mandate claim |
| Mandatory register | The RoPA | The s. 3.8 **incident** register (5-year entries, CAI on request) | Kept separately; not folded into this record |
| DPO | Conditional designation | Universal person in charge, CEO default, written delegation | `dpo: none` is never lawful for Québec scope |
| Transfers | Third countries (Chapter V) | **Any communication outside Québec**, incl. rest of Canada; per-transfer assessment + written agreement | Extra transfer entries with `docs`-borne assessment facts; slug `unknown` |
| Publication | Nothing published | Officer identity, policy summaries, confidentiality policy on the website | Publication set is separate from the record; flag gaps counsel-side |

## 7. Source notes

- P-39.1 as amended by Law 25 (S.Q. 2021 c. 25), ss. 3.1–3.3, 3.5–3.8, 8.2, 17 —
  corroborated via BLG, Fasken, Gowling, McCarthy Tétrault, BCLP, CFIB, Termly.
  `[web search — verify]` (2026-08-19). Exact English wording: fetch legisquebec when
  reachable.
- Incident-register regulation (in force 2022-12-29; entry content; 5-year retention) — BLG,
  Fasken, Clyde & Co; regulation section numbers UNVERIFIED. `[web search — verify]`
- Penalties (s. 90.12 AMPs $10M/2%; s. 91 penal $25M/4%) — McCarthy, Osler, Greenberg
  Traurig. `[official publication]` (legisquebec.gouv.qc.ca, penalty and offence sections read 2026-12-31) Individual-fine floors and repeat-doubling: UNVERIFIED.
- No-register-mandate finding: the consolidated statute was searched for "register" on
  2026-12-31. The only registers are the s. 3.8 incident register and the Commission's register of
  personal information agents. `[official publication]` (legisquebec.gouv.qc.ca, full text read 2026-12-31)
- CAI guidance encouraging inventories as good practice: UNVERIFIED.
