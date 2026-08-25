# Seed Library Catalog

Pre-built activity entries harvested from published records of processing activities and
regulator templates, for the Init-from-seeds path (SKILL.md Step 0). Read this file before
instantiating any seed.

## What a seed is — and is not

A seed is a *typical pattern* for a common processing activity, shaped to register schema v1.
It is not a fact about the user's processing. Standing rules, all regression-pinned:

1. Every seed carries `provenance: assumed` and keeps it until the user confirms each value —
   only then may a field gain `field_provenance: stated`.
2. Entity-specific leaves ship as the explicit value `unknown` (`toms`, most retention limits,
   `third_country` flags on vendor recipients) and render as open questions. Never fill them
   from the seed's source — another organisation's security measures are not the user's.
3. Grounded values (the `grounded:` list per seed) are real published facts of the *source*
   organisation. They are defaults to confirm with the user, never facts to assert. Say which
   values came from a seed in the delivery summary.
4. `transfers: none` in a seed is a placeholder consistent with `third_country: unknown` — on
   instantiation apply EDPB Guidelines 05/2021 (see `references/guidance.md`) to every vendor
   recipient and add transfer entries where flags resolve to true.
5. Seed `id`s are suggestions; keep them stable once instantiated (they are join keys).

## Legal-basis translation (Regulation 2018/1725 → GDPR)

EU-institution records (EDPS, EDPB) state bases under Reg. 2018/1725. Seeds pre-translate as
follows; institution-specific bases were replaced with the nearest private-sector GDPR basis,
which the user must confirm:

| Source basis (2018/1725) | GDPR spine | Note |
|---|---|---|
| Art. 5(1)(a) public task | Art. 6(1)(e) — or Art. 6(1)(f) for private entities | Seeds use 6(1)(f) since users here are mostly private-sector |
| Art. 5(1)(b) legal obligation | Art. 6(1)(c) | direct analog |
| Art. 5(1)(d) consent | Art. 6(1)(a) | direct analog |
| Art. 10(2)(e)/(g) special categories | Art. 9(2)(e)/(g) | direct analogs |

## Seed index

| seed_id | Role | Grounding | Source |
|---|---|---|---|
| website-analytics | controller | High — purposes, categories, retention from EDPB-0009 (March 2024) | edpb.europa.eu record PDF |
| stakeholder-events | controller | High — purposes, categories, retention from EDPB-18 (February 2026) | edpb.europa.eu record PDF |
| staff-expenses | controller | Medium — purposes/categories from EDPS record no. 57; NB the source treats the card provider (AirPlus) as a *separate controller* for the payment-network side, not a processor — probe the user's provider's role before keeping the seed's processor default | edps.europa.eu record PDF |
| videoconferencing | controller | Medium — EDPS record no. 58; NB the source treats platform-config decisions as a separate controllership of the hosting institution — probe whether the user's setup splits controllership similarly | edps.europa.eu record PDF |
| hr-payroll | controller | Pattern only | CNIL template examples; university registers |
| hr-recruitment | controller | Pattern only — sibling of the example-register entry (same id); never instantiate both into one register | CNIL template examples |
| crm-b2b | controller | Pattern only; ePrivacy channel rules flagged in lawful_basis | CNIL template examples |
| cctv-premises | controller | Pattern only; where UK, note ICO surveillance guidance; a DPIA screen is commonly triggered — suggest dpia-generator | University registers; EDPB Guidelines 3/2019 context |
| customer-support | controller | Pattern only | ICO controller template structure |
| whistleblowing | controller | Pattern only; art10 flag with Directive 2019/1937 basis — confirm the national implementing law and cite it specifically | CNIL sensitive-processing example |
| newsletter-communications | controller | Medium — purposes, subjects and categories from EDPS record no. 47 (Quick News for DPOs: email addresses of subscribers who requested it); retention not in the harvested extract, ships `unknown` | edps.europa.eu record PDF |
| visitor-access | controller | Medium — purposes and the 1-year visit-record retention (extendable for investigations) from EDPS record/notice no. 38; identity-document capture is site-policy-dependent — confirm before keeping that category | edps.europa.eu record PDF |
| infosec-incidents | controller | Medium — purposes (incident investigation, security awareness) from EDPS record no. 50; the source uses CERT-EU as processor — the seed generalises to a security-operations provider. Recital 49 legitimate-interest basis to confirm; where NIS2 implementing law applies, Art. 6(1)(c) may govern | edps.europa.eu record PDF |
| social-media-pages | controller | Pattern only — shaped on EDPS records no. 54 (use of social media) and no. 71 (Spotify): platforms treated as *separate controllers* for their own processing. NB CJEU C-210/16 (Wirtschaftsakademie) makes page operators *joint* controllers for page-insights data on some platforms — probe which posture applies and record any Art. 26 arrangement | edps.europa.eu record PDF |
| dsr-handling | controller | Pattern only; identity-verification copies must be minimised after verification — the seed's retention criteria say so, keep that language | ICO controller template structure |
| finance-accounting | controller | Pattern only; sole traders make supplier data personal data — do not scope the entry to companies only | CNIL template examples |
| sickness-absence | controller | Pattern only; art9 flag with Art. 9(2)(b) basis (+ DPA 2018 Sch. 1 Part 1 para 1 where UK); probe whether the occupational-health provider acts as controller or processor — the answer changes the recipients row | ICO special-category guidance; university registers |
| hr-training | controller | Pattern only | University registers (staff development) |
| it-msp-processor | processor | Pattern only; controllers-by-reference pattern per register-schema.md — sibling of saas-hosting-processor: use this one where the entity administers *client-owned* systems, the SaaS seed where it hosts its *own* platform; both may apply to one entity | ICO processor template structure |
| saas-hosting-processor | processor | Pattern only; controllers-by-reference pattern per register-schema.md | ICO processor template structure |

## Further source pools (for expanding this library)

- EDPB centralised register and EDPS records register — dozens more per-activity records.
- Every EU institution/agency publishes an Art. 31 register (FRA, EMA, Commission DPR-EC
  register); translate bases per the table above.
- ICO (controller + processor xlsx), CNIL (.ods with worked example), Belgian DPA (simplified
  xlsx), Cayman Ombudsman (model xlsx — non-GDPR overlay candidate) templates.
- UK university and council RoPAs (Sussex, Liverpool, Derby, Manchester) — controller-side
  breadth: HR, alumni, research, CCTV.
- W3C Data Privacy Vocabulary (DPV) — now vendored (`references/dpv/`, v2.1 snapshot) and
  powering the optional `concepts:` annotation layer plus `export_ropa.py`. Fifteen seeds
  carry conservative DPV purpose/data-subject/processing tags (annotations, never facts —
  the free text remains the record; five seeds carry none because no vendored concept fits
  cleanly, which is the correct outcome, not a gap to fill). New seeds may add tags only
  where the mapping is obvious; the regression suite validates every tag against the
  snapshot via the instantiation check.

Harvest rule: fetch the source via web tools, extract only structure and typical values,
paraphrase descriptions, keep the citation, and never copy an organisation's TOMs into a
seed as anything but `unknown`.
