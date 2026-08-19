# Register Schema (schema_version: 1)

One YAML file per legal entity: `register-<entity-slug>.yaml`. Never merge entities
into one file; a group with three controllers keeps three registers. The register is
the user's asset — the .docx is a rendered view of it.

## Top level

| Key | Required | Notes |
|---|---|---|
| `schema_version` | yes | integer, currently `1` |
| `jurisdictions` | no (default `[eu-gdpr]`) | spine: `eu-gdpr`, `uk-gdpr`. Overlay regimes with a module in `references/jurisdictions/` also validate (currently `br-lgpd`, `ch-fadp`, `cn-pipl`, `tr-kvkk`, `sa-pdpl`, `th-pdpa`, `za-popia`, `ca-qc-law25`) — the validator warns counsel-side naming the module; read it before intake and delivery. Any other code fails validation — record on the GDPR spine and flag the coverage gap in the delivery summary |
| `entity` | yes | see below |
| `vendors` | no | shared-recipient registry for large registers: a mapping `vendor-slug: {name, third_country, contact?, docs?}`. `name` and `third_country` (true / false / `unknown`) are mandatory per entry — the registry states each vendor's facts **once**, so a register with many activities cannot drift copy by copy. Activities reference entries as `recipients: [{vendor: vendor-slug}]` (an optional `note` may ride along; any other local key is an error — the registry is authoritative). Dangling references fail validation; a vendor's `third_country: unknown` surfaces as one open question, humanized to the vendor's name, in every record whose activities reference it |
| `activities` | yes, non-empty | see below |

## `entity`

| Key | Required | Notes |
|---|---|---|
| `name` | yes | legal entity name (Art. 30(1)(a) / 30(2)(a)) |
| `contact` | yes | postal + email in one string, or a mapping |
| `representative` | key must be present | `{name, contact}`, or the strings `none` / `not_required` — the record must state the position, never leave it blank |
| `dpo` | key must be present | `{name, email}` or `none` |

## `activities[]` — common fields

| Key | Required | Notes |
|---|---|---|
| `id` | yes, unique | slug; stable across updates — it is the join key for `dpia_ref` and future imports |
| `name` | yes | |
| `role` | yes | `controller` \| `processor` \| `joint` — selects the mandatory field set |
| `status` | yes | `active` \| `planned` \| `retired`. Retired entries stay in the register as history but are excluded from the rendered record by default (`--include-retired` to override) — the producible record reflects current and planned processing. Non-active status renders as a row; active does not |
| `provenance` | no (default `stated`) | `stated` \| `assumed` \| `imported:SOURCE` (e.g. `imported:dpia`). Entry-level `assumed` renders as one note in the record's Open Questions, not a tag on every row; per-field `field_provenance` overrides render inline on their row |
| `field_provenance` | no | per-field overrides, same vocabulary |
| `dpia_ref` | no | `none` or `{file, date, screen, residual_summary, art36}` — the Art. 24 accountability link. The full structure lives in the YAML only; the rendered producible record cites file + date, never the screen conclusion, residual ratings or Art. 36 status — a record produced under Art. 30(4) does not volunteer risk conclusions that belong in the DPIA |
| `recipients` | controller: yes | list of `{name, third_country: bool}` entries and/or `{vendor: slug}` references into the top-level `vendors` registry; `third_country: true` (stated locally or resolved from the registry) requires a matching `transfers` entry (when the safeguard is not yet confirmed, record the entry with `mechanism: unknown` — it renders as an open question instead of blocking). Apply EDPB Guidelines 05/2021's three cumulative criteria when flagging: remote access from a third country or third-country cloud storage makes a recipient a third-country recipient even if no data is "sent"; purely internal same-controller access abroad is not a transfer (Art. 32 still applies); same-group entities can be separate controllers, so intra-group disclosures may still be transfers. See `references/guidance.md` |
| `transfers` | conditional | `none`, `unknown`, or a **list** of `{destination, mechanism, recipient, docs}` (a single transfer still goes in a one-item list — any other shape fails validation). `mechanism`: one vocabulary slug — `adequacy`, `dpf`, `sccs`, `bcrs`, `art49-DEROGATION`, `idta`, `uk-addendum`, `unknown` — or a list of them where one destination rests on several instruments (e.g. `[sccs, uk-addendum]` for an EU+UK register). `recipient` (optional): the `recipients[].name` value(s) — or vendor slug(s) — this transfer covers, string or list; a value naming no recipient of the activity fails validation (a typo'd link would render "covers: …" pointing at nothing). Renders inline so large registers stay unambiguous. A transfers list on an activity with **no** third-country-flagged recipient draws a counsel-side warning (the mirror of the coherence gate — usually a missed flag or a stale entry). The YAML keeps the slugs; the rendered record humanizes them to instrument names ("Standard Contractual Clauses (Art. 46(2)(c))", "EU–US Data Privacy Framework (Art. 45 adequacy)", "Art. 49 derogation (…)") |
| `owner` | no | voluntary review-cadence field (ICO practice: data mapping with assigned owners): the business owner accountable for this entry's facts. YAML-only — never rendered into the producible record |
| `last_reviewed` / `review_due` | no | voluntary ISO dates (`YYYY-MM-DD`, quoted). A malformed date fails validation; a past `review_due` draws a counsel-side staleness warning naming the owner. YAML-only — never rendered |

Any leaf may carry the explicit value `unknown` — it validates, renders as an
open-question flag, and fails only under `--strict`. A missing mandatory field never
validates. This is the register's version of the never-fabricate rule: an honest
unknown beats a silent blank and beats an invented value.

## Controller / joint fields (Art. 30(1)(b)–(g))

| Key | Required | Art. 30 |
|---|---|---|
| `purposes` | yes | (1)(b) |
| `data_subjects` | yes | (1)(c) |
| `data_categories` | yes | (1)(c) — items are strings or `{name, special_category: art9\|art10}` |
| `special_category_basis` | if any art9/art10 flag | conditional completeness; where `uk-gdpr` is declared, cite the DPA 2018 Schedule 1 condition alongside the Art. 9(2)/Art. 10 ground (ICO guidance) |
| `recipients` | yes | (1)(d) |
| `transfers` | if any third-country recipient | (1)(e) |
| `retention` | yes | (1)(f) — `{limit, criteria}`; a limit that states no actual limit ("as long as necessary") with no criteria is a coherence contradiction (exit 3). A concrete period anywhere in the limit ("7 years … as necessary for tax law") defeats the flag |
| `toms` | yes | (1)(g) — a general description or a reference to the ISMS document that carries it |
| `lawful_basis` | no | voluntary field — not an Art. 30(1) item, but ICO-recommended good practice (document the basis and the reasons for it); renders labelled "voluntary" |
| `data_source` | no | voluntary field — ICO-recommended (source of the personal data, also needed for privacy notices); renders labelled "voluntary" |
| `joint_controllers` | if role `joint` | Art. 26 arrangement reference |

## Processor fields (Art. 30(2))

| Key | Required | Art. 30 |
|---|---|---|
| `controllers` | yes | (2)(a) — the text requires the name and contact details of each controller; where a customer list is impractical to inline, record it by reference to the authoritative source (e.g. "All customers under executed DPAs; authoritative list maintained in the billing system, available on request") — the register must say where the names live, never substitute a bare category |
| `processing_categories` | yes | (2)(b) |
| `transfers` | if any third-country recipient/sub-processor | (2)(c) |
| `toms` | yes | (2)(d) |

## Validation exit codes

- `0` — valid (gaps allowed unless `--strict`)
- `1` — input / schema / completeness error (missing mandatory field, bad role,
  duplicate id, uncovered jurisdiction, missing `dpo`/`representative` key,
  dangling vendor reference or transfer-recipient link, malformed review date)
- `3` — coherence contradiction (third-country recipient with no transfer entry;
  vague retention limit with no criteria)

`build_ropa.py` refuses to render on any nonzero validation, refuses under `--strict`
while open gaps remain, and exits `2` when the public docx OOXML validator rejects a
.docx it wrote or a written .xlsx workbook fails to reopen. Render flags:
`--format docx|xlsx|both` (the workbook carries Record / Controller / Processor /
Open questions sheets, one activity per row, same humanization and disclaimers);
`--activity id[,id]` renders a subset (unknown ids exit 1; the partial render is
announced); multi-activity records open with a navigation index table.

## Spreadsheet import (`import_xlsx.py`) and register diff (`diff_register.py`)

`scripts/import_xlsx.py` maps a spreadsheet RoPA (one activity per row, .xlsx or
.csv) into schema v1 with `provenance: imported:xlsx`: `--template` writes the
canonical header row; sheet silences become explicit `unknown`s; recipients named
in `third_country_recipients` get `third_country: true`, all others `unknown`;
`transfers` cells hold `Destination: mechanism[+mechanism]` entries; a cell outside
the mechanism vocabulary or a malformed date is a clean exit-1 error, never a guess.
Merging into an existing register (`--into`) runs a conflict gate: a sheet value
disagreeing with a non-`unknown` register value stops the run (exit 3, nothing
written) until the user decides and `--prefer register|sheet` resolves; `--out`
must differ from `--into` (never in place); the merged register is re-validated.

`scripts/diff_register.py OLD.yaml NEW.yaml` reports what changed in register
vocabulary — entity fields, jurisdictions, vendors, activities added/removed and
field-level old → new pairs by activity id — for Add/Update delivery summaries and
audit notes. `--json` for machines; `--exit-code` exits 4 on differences (distinct
from the validator's 1/3).

## DPIA manifest → register mapping (`import_dpia.py` for structured fields; narrative facts manual)

The dpia-generator's builder manifest (documented in that skill's
`scripts/build_dpia.js` header) is the machine-readable source for a DPIA's
structured facts. `scripts/import_dpia.py` consumes it directly and derives
`dpia_ref` the same way the DPIA builder does — computed from the risk
register's likelihood × severity scores, never trusted as asserted prose:

| DPIA manifest (structured) | Register field | How |
|---|---|---|
| `systemName` | `name` | script (scaffold only) |
| `date` + `docTitle` initials (or `outputFilename`) | `dpia_ref.file`, `dpia_ref.date` | script — mirrors the builder's filename convention |
| `riskRegister` rows | `dpia_ref.residual_summary` | script — ratings derived via the DPIA's 3×3 matrix mapping |
| `riskRegister` rows (+ post-mitigation scores) | `dpia_ref.art36`: `true` \| `false` \| `"conditional"` | script — any High residual → `true`, unless every High falls below High post-mitigation → `"conditional"` |
| `regulatorConclusions` / legacy `art36` | cross-check only | script exits 3 if the declaration contradicts the derived answer |
| Art. 35 triggering screen | `dpia_ref.screen` | narrative in the manifest — pass `--screen`, or map manually |

The Art. 30 substance lives in the manifest's **narrative blocks** and is not
machine-extractable — map it manually and tag every mapped field
`imported:dpia` in `field_provenance` (or set entry `provenance: imported:dpia`
when the whole entry derives from the DPIA):

| DPIA intake / narrative | Register field |
|---|---|
| purpose (intake item 1) | `purposes` |
| data categories (item 2) | `data_categories` (+ art9/art10 flags) |
| data subject categories (item 3) | `data_subjects` |
| recipients / processors / sub-processors (item 4) | `recipients` |
| retention (item 5) | `retention` |
| cross-border transfers + mechanism (item 6) | `transfers` |
| existing controls + Section 4/5 technical-organisational mitigations | `toms` (seed only — record what exists, not what is merely recommended; a recommended-but-unimplemented mitigation is not a TOM) |

Import-conflict gate (mechanical in the script; applies to the manual path
too): if a register entry already exists for the same activity and a mapped
value conflicts with it, stop and show the diff — never silently overwrite;
ask which value governs, then re-run with `--prefer register|manifest`. The
register and the DPIA disagreeing about the same processing is the
contradiction a reviewing DPO sees first. `--check` runs the comparison
read-only (exit 3 on contradiction) — use it to verify an existing register
against a delivered DPIA without writing anything.
