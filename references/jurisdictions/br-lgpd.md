# Brazil LGPD — Registro das Operações de Tratamento (Art. 37)

**Regime code:** `br-lgpd` (overlay on the GDPR spine). The instrument is the LGPD's record of
processing operations — Art. 30's closest Brazilian analog. The register keeps recording on the
GDPR-spine field set (which over-satisfies Art. 37); this module carries what differs and what the
delivery summary must say. Read it before intake and again before delivery on any run declaring
`br-lgpd`.

> **VOLATILITY BANNER — re-verify before relying.** The ANPD's regulatory agenda is active: the
> simplified-record template for small agents and the international-transfer regulation's
> resolution number were not primary-source verified at build (2026-08-10; gov.br/planalto
> fetches historically return HTTP 403 — corroboration below is by web search). When an
> instrument lands or a pinpoint is fetched, update this module and the registry note together.

## 1. Instrument and duty

- **Lei nº 13.709/2018 (LGPD), Art. 37:** the controller **and the operator** (processor) shall
  keep records of the personal data processing operations they carry out, **especially when based
  on legitimate interest**. `[web search — verify]` (duty text corroborated 2026-08-10)
- No enumerated content list: Art. 37 does not itemize fields the way Art. 30(1)/(2) does. The
  GDPR-spine field set satisfies it with room to spare — **produce the full spine; nothing in it
  is surplus for Brazil.**
- Regulator: **Autoridade Nacional de Proteção de Dados (ANPD)**.

## 2. Who keeps the record

Both roles, same as the spine: controller entries (Art. 30(1) fields) and operator entries
(Art. 30(2) fields). The per-entity file convention is unchanged — one register per legal entity.

## 3. Content crosswalk and field notes

| Spine field | LGPD note |
|---|---|
| `lawful_basis` (voluntary on the spine) | **Effectively required for `br-lgpd`-scope entries** — Art. 37's "especially when based on legitimate interest" makes the basis the record's most scrutinized fact. Record the **Art. 7 hypothesis (ten bases, not six) or Art. 11 sensitive-data hypothesis** — never transplant the Art. 6 GDPR label; they do not map one-to-one. `[web search — verify]` |
| `data_categories` special flags | Keep the spine's `art9`/`art10` vocabulary. Note in `special_category_basis` where the Art. 5(II) *dados sensíveis* list diverges from Art. 9 (e.g. religious conviction, union membership framing); LGPD has no direct Art. 10 criminal-conviction category — criminal-records processing sits under separate rules. UNVERIFIED — flag, don't assert, in the record. |
| `entity.dpo` | Maps to the **encarregado (Art. 41)** — required for controllers generally; small agents are waived from appointing one but must still publish a contact channel (Res. CD/ANPD nº 2/2022). `[web search — verify]` Record name/contact; `none` needs the small-agent footing stated in the delivery summary. |
| `entity.representative` | LGPD has **no Art. 27-style representative requirement**; `not_required` is the normal value for Brazil-only scope. UNVERIFIED. |
| `transfers` | See §5 — the mechanism slugs are GDPR-shaped. |

## 4. Derogation screen (replaces the Art. 30(5) screen for this regime)

There is no Art. 30(5) analog exempting small enterprises from keeping records. Instead,
**Resolução CD/ANPD nº 2, de 27 de janeiro de 2022** (agentes de tratamento de pequeno porte —
ME, EPP, MEI, startups, natural persons, nonprofits) allows a **simplified record** per an ANPD
template, waives the encarregado appointment, and doubles response timeframes.
`[web search — verify]` (corroborated 2026-08-10). Screen consequence for the delivery summary:
a qualifying small agent **still keeps records — simplified, not exempt**; the full GDPR-spine
register always satisfies the simplified option, so the note is informational, never a reason to
record less.

## 5. Transfers and mechanism vocabulary

- LGPD Arts. 33–36 govern international transfers; the ANPD's international-transfer regulation
  provides **Brazilian SCCs** — the resolution number (recalled as "19/2024") is **unconfirmed**;
  do not cite it until fetched (a 2024-resolution search surfaced nº 15/2024, incident
  communication — a different instrument). Brazil has no adequacy list mirroring the EU's as of
  build. UNVERIFIED.
- **Mechanism-slug caveat (hard rule):** the YAML `mechanism` vocabulary is GDPR-shaped. For a
  Brazil-leg transfer, `sccs` denotes the **Brazilian** SCCs only if executed as such — name the
  actual instrument in the transfer's `docs` field; `dpf`, `idta`, `uk-addendum` and `adequacy`
  have **no LGPD meaning** and a Brazil leg resting on them alone is an open question — use
  `mechanism: unknown` for that leg rather than a slug that only holds for the EU/UK leg.

## 6. Production posture

Producible on regulatory demand: the ANPD may request records (and may order an RIPD under
Art. 38 — a different document; keep risk analysis in the DPIA/RIPD, never in this record). No
filing, no consultation mechanism. Sanctions context: fines up to 2% of Brazil-sourced revenue
capped at R$50M per infraction. UNVERIFIED. Portuguese-language delivery may be expected on an
ANPD demand; record translation status in the delivery summary where relevant.

## 7. Divergence that changes the record

| Area | GDPR spine | LGPD | Effect on the register |
|---|---|---|---|
| Basis documentation | `lawful_basis` voluntary (ICO good practice) | Art. 37 singles out legitimate interest | Treat `lawful_basis` as required for LGPD-scope entries; use Art. 7/11 vocabulary |
| SME relief | Art. 30(5) exemption (narrow, WP29 reading) | Simplified record for small agents, never exemption | Delivery-summary note only; record the full spine regardless |
| DPO | Art. 37 GDPR designation tests | Encarregado near-universal for controllers; small-agent waiver | `dpo: none` needs stated small-agent footing |
| Transfer instruments | Art. 45/46/49 vocabulary | ANPD mechanisms (Brazilian SCCs etc.) | Slug caveat in §5; instrument named in `docs` |

## 8. Source notes

- Lei nº 13.709/2018, Art. 37 — planalto.gov.br. `[web search — verify]` (duty text corroborated
  2026-08-10; fetch for verbatim Portuguese text).
- Resolução CD/ANPD nº 2, de 27 de janeiro de 2022 — gov.br/anpd. `[web search — verify]`
  (simplified records, encarregado waiver, doubled timeframes corroborated 2026-08-10).
- ANPD international-transfer regulation — resolution number UNVERIFIED; do not cite until fetched.
- Sibling grounding: the dpia-generator skill's `references/jurisdictions/brazil-lgpd.md` (RIPD
  module) carries the Art. 38 RIPD side, the Art. 7 ten-bases detail and the ANPD volatility
  posture this module inherits.
