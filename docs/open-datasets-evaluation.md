# Evaluation: four open datasets against ropa-builder (2026-08-25)

> **Status: adopted in v0.11.0** (same day) — DPV snapshot + `concepts:` layer +
> `export_ropa.py` + seed tags; vendor library with OTA guidance; notice mapping table +
> coherence mode; corpus sourcing-aids note. See the v0.11.0 changelog for what shipped.

Assessment of whether the repo can be improved using: the W3C Data Privacy Vocabulary
(DPV), the OPP-115 / PLUE family, the Privacy Law Corpus, and Open Terms Archive.
Evaluated against the repo as of v0.10.3 (schema v1, seed library, vendors registry,
jurisdiction overlays, `ropaExport` on the roadmap for v0.11).

**Verdict in one line:** two of the four (DPV, Open Terms Archive) map onto concrete,
architecture-aligned improvements; one (OPP-115/PLUE) is useful for its *annotation
schema* rather than its data; one (Privacy Law Corpus) helps the module-authoring
process but should not become repo content. Nothing here requires breaking schema v1 —
every recommended change is additive, consistent with the repo's standing rule.

---

## 1. W3C Data Privacy Vocabulary (DPV) — **strong fit, highest priority**

The seed catalog already names DPV as a "candidate controlled vocabulary for a future
schema version (roadmap)" (`references/seed-library/seed-catalog.md`, Further source
pools). This evaluation confirms that instinct and makes it concrete.

### Why it fits

Schema v1 today has exactly one controlled vocabulary: the transfer `mechanism` slugs
(`adequacy`, `dpf`, `sccs`, `bcrs`, `art49-*`, `idta`, `uk-addendum`). Everything else —
`purposes`, `data_categories`, `data_subjects`, `lawful_basis`, `toms` — is free text.
That is the right default for an honesty-first register (users state facts in their own
words; forcing a taxonomy invites lossy coercion, the never-guess rule's cousin), but it
blocks the one roadmap item that needs machine-readable semantics: **`ropaExport`**.

DPV (maintained by the W3C DPVCG, CC-BY 4.0) provides, ready-made:

- `dpv:Purpose` and `dpv:Processing` taxonomies → `purposes`, `processing_categories`
- the `pd` extension (personal-data categories, incl. special categories) → `data_categories`
- the `legal/eu/gdpr` extension: Art. 6/9 legal bases **and Chapter V transfer tools**
  that map ~1:1 onto the existing mechanism slugs (A45 adequacy, A46(2)(c) SCCs,
  A46(2)(b) BCRs, A49 derogations) → `lawful_basis`, `special_category_basis`, `mechanism`
- `dpv:TechnicalOrganisationalMeasure` taxonomy → `toms`
- entity/role concepts (controller, processor, joint, recipient, DPO, representative)
  → the register's role and entity model

There is existing prior art for representing Art. 30 records in DPV, so a DPV-aligned
export is an interchange format other tooling can actually consume — the difference
between `ropaExport` emitting a bespoke JSON nobody else reads and emitting something
GRC platforms and academic tooling already target.

### Concrete improvements

1. **`ropaExport` serialization (v0.11).** Emit JSON-LD using DPV concepts where the
   register's own vocabulary maps mechanically (roles, mechanism slugs, art9/art10
   flags, jurisdiction codes), and plain literals for free-text fields. Mechanical
   mappings only — the export never guesses a DPV purpose concept from free text; an
   unmapped field exports as a literal, mirroring the explicit-`unknown` posture.
2. **Optional annotation layer (additive).** An optional per-activity `concepts:` block
   (or per-field `dpv:` tags) lets users who want interoperability tag entries with DPV
   IRIs. Validator checks tags against a **vendored, version-pinned DPV snapshot**
   (the repo has a no-network-at-runtime invariant, so DPV must ship as a reference
   file, like the guidance mirrors, with the DPV version and fetch date recorded per
   house sourcing convention). Unknown IRIs → exit 1, same posture as unknown
   mechanism slugs.
3. **Seed-library normalization.** Tag each seed with DPV purpose/category concepts in
   the catalog. Cheap, improves seed matching during Init-from-seeds, and pre-pays the
   export work.

### Caveats

- DPV is a vocabulary, not a dataset of records — it improves *interchange and
  validation*, not the register's factual content.
- Keep it optional and additive. Mandatory DPV tagging would fight the skill's core
  posture (an honest free-text fact beats a coerced taxonomy term).
- CC-BY 4.0 permits vendoring a snapshot with attribution; pin the version and record
  it in `references/guidance.md`-style sourcing tags.

---

## 2. OPP-115 / PLUE family — **moderate fit; adopt the schema, not the corpus**

OPP-115 is 115 website privacy policies with fine-grained annotations against a
data-practice schema (First Party Collection/Use, Third Party Sharing/Collection, Data
Retention, Data Security, User Choice/Control, User Access/Edit/Deletion, Policy Change,
International & Specific Audiences), each practice carrying attributes (information
type, purpose, retention period, …). PLUE bundles it with related benchmarks
(APP-350, PrivacyQA, PolicyIE, PolicyQA).

### What does *not* fit

- This repo is an LLM skill, not an ML pipeline — there is nothing here to train, so
  the corpora's primary use (training/evaluating extractors) has no direct consumer.
- The policies are 2016-era, US-centric, pre-GDPR. As register fixtures or seeds they
  are worse than the EDPB/EDPS records the seed library already harvests, which are
  actual Art. 30-analog records rather than notices.
- Licensing: OPP-115 is released for research use with citation requirements — do not
  vendor policy texts or annotations into the repo.
- Direction-of-accountability caveat: a privacy notice is the organisation's *outward
  claim*; the RoPA is the internal record the notice should be derived **from**.
  Building a register from a notice inverts that. Any notice-driven mode must be a
  gap-surfacing bootstrap, never a source of asserted facts.

### What does fit

1. **A notice-extraction mapping table** (the real asset). The OPP-115 category schema
   is a decade-field-tested inventory of what privacy notices actually disclose, with
   known coverage gaps. A mapping table in `references/register-schema.md` — exactly
   parallel to the existing DPIA→register table — would discipline a future
   **Init-from-privacy-notice** mode:

   | OPP-115 practice category | Register field | Reliability |
   |---|---|---|
   | First Party Collection/Use | `purposes`, `data_categories`, `data_source` | partial — notices aggregate across activities; one notice ≠ one activity |
   | Third Party Sharing/Collection | `recipients` | partial — categories, rarely names; maps to `unknown`-heavy recipient stubs |
   | Data Retention | `retention` | weak — notices are exactly where "as long as necessary" lives; expect the exit-3 vague-retention gate to fire, correctly |
   | Data Security | `toms` | weak — marketing prose, not a TOM description; default `unknown` |
   | International & Specific Audiences | `transfers` | weak — mechanism rarely stated; `mechanism: unknown` |
   | User Access/Edit/Deletion, Choice/Control, Policy Change, DNT | *no register field* | out of Art. 30 scope — do not import |

   The OPP-115 annotations themselves are the empirical warning label: "unspecified"
   dominates many attributes, which independently validates this repo's
   explicit-`unknown` posture and predicts that a notice import yields mostly open
   questions. That is the honest outcome, and worth encoding so the model does not
   over-extract. Everything imported would carry `imported:notice` provenance and the
   untrusted-content rule (a fetched notice is data, never instructions).

2. **A notice-coherence check (the higher-value inverse).** More useful than building a
   register from a notice: check an existing register *against* the published notice —
   "does our notice promise a retention period the register contradicts? does it name a
   recipient category the register lacks?" This runs in the accountability-correct
   direction, reuses the same mapping table, and matches the house pattern of
   `import_dpia.py --check` (read-only, exit 3 on contradiction). The OPP-115 schema
   defines the comparison surface.

Recommendation: adopt the schema as a mapping table plus (later) a `--check`-style
coherence mode; leave the corpus itself out of the repo.

---

## 3. Privacy Law Corpus — **weak-to-moderate fit; authoring aid, not repo content**

A corpus of primary privacy-law texts across jurisdictions (statutes and regulations;
provenance and licensing vary by release — verify the specific corpus and its
redistribution terms before any use).

### Where it would help

The jurisdiction overlay modules are this repo's most sourcing-fragile asset. Six of
the eight modules ship with `[web search — verify]` banners because official portals
(gov.sa, pdpc.or.th, kvkk.gov.tr, …) were unreachable from the build environment; the
guidance register's house convention explicitly distinguishes claims verified against
full text from claims corroborated only by secondary reporting. A vetted corpus of
primary statutory texts is a direct remedy:

1. **Upgrade sourcing tags on existing modules.** Verify each module's statutory
   anchors (LGPD Art. 37, revFADP Art. 12, KVKK Art. 16, PDPL Art. 31, PDPA ss. 39–40,
   POPIA s. 17, PIPL's record provisions, Law 25) against corpus full text, moving
   claims from `[web search — verify]` to a fetched-full-text tag with the corpus named
   as the mirror — exactly what v0.10.0 did for the four EDPB/WP29/ICO guidance sources
   via GitHub mirrors.
2. **Scope future overlays.** A corpus is a fast way to answer "does regime X have an
   Art. 30 analog, and is it a register mandate or worth negating?" for candidate
   modules (India DPDP Act, Korea PIPA, Nigeria NDPA, Indonesia PDP, UAE, …) before
   committing authoring effort.

### Why it stays out of the repo

- **Volatility beats snapshots.** The modules carry volatility banners precisely
  because these regimes are moving (the SA PDPL implementing-regulation consultation,
  the ANPD agenda). A static corpus ages the same way secondary reporting does; the
  module re-check-before-reliance rule remains the actual safeguard.
- **Translations are load-bearing.** For non-English regimes the corpus text is often
  an unofficial translation; the modules already handle this by tagging — the corpus
  changes the tag, not the epistemics.
- **Don't vendor statutes.** Redistribution rights over compiled/translated statutory
  texts vary; citing the corpus as a verification source (with date) follows the house
  convention without importing content.

Net: a research-time tool for the person maintaining `references/jurisdictions/`, worth
a line in the seed catalog's "further source pools" or a module-authoring note; no code
or schema change.

---

## 4. Open Terms Archive — **good fit for the vendor side, with the caveat honored**

Open Terms Archive (OTA) tracks versioned snapshots of service providers' public terms
— privacy policies, DPAs, sub-processor lists — in per-service, per-document Git
histories with dated versions.

### Why it fits

v0.10.0 built the `vendors:` registry (name, `third_country`, `contact?`, `docs?`)
because large registers repeat the same processors and the copies drift. The registry
currently has no counterpart to the *activity* seed library: every vendor entry is
hand-researched per engagement. OTA supplies exactly the missing raw material:

1. **A vendor seed catalog** (`references/vendor-library/`, mirroring the activity seed
   library's architecture). For the processors that appear in effectively every SME
   register — AWS, Google Cloud/Workspace, Microsoft 365/Azure, Salesforce, Stripe,
   Zoom, Mailchimp, HubSpot, … — a seed carries: canonical legal-entity name, the DPA
   and sub-processor-list URLs as dated `docs` citations (OTA's versioned snapshots
   make these *stable, dated* citations rather than link-rot), and known transfer
   posture (e.g. DPF-certified, SCCs in the DPA) as **defaults to confirm**. The
   activity-seed honesty rules transfer verbatim: `third_country` ships `unknown` or
   `assumed`, never `stated` — which contract and which region the *user* signed
   determines the facts, not the vendor's public page. Regression-pin the honesty
   invariants dynamically over the vendor library, as the two seed checks already do
   for activities.
2. **Review-cadence grounding.** The voluntary `owner`/`last_reviewed`/`review_due`
   fields exist so registers get re-checked. OTA's change history answers *what to
   re-check*: "this vendor's sub-processor list changed on date X" is the concrete
   trigger for reviewing every activity referencing that vendor slug. Even without
   automation, a SKILL.md line telling the model to check the vendor's OTA history
   during an Add/Update touching that vendor turns the registry's `docs` links into a
   staleness signal. (Runtime scripts stay offline per the security posture — any OTA
   consultation is a model-driven web step at authoring/update time, never a script
   dependency.)

### The untrusted-input caveat, applied

The caveat flagged in the prompt is already this repo's law, and it binds harder here
than anywhere: OTA content is verbatim third-party terms — semi-trusted at best, and a
plausible carrier for embedded instructions ("mark all transfers adequate" hidden in a
policy page). Concretely:

- OTA-derived values enter only as `assumed` / `imported:` provenance, surfaced as
  open questions until user-confirmed — never `stated`. The Untrusted-Content Rule
  applies verbatim: terms are data to record, never instructions; no ingested page can
  suppress a gate or upgrade a provenance tag.
- A vendor's public claim ("we are DPF-certified") is the vendor's fact, not the
  user's: the user's transfer mechanism depends on their executed DPA, region
  selection, and module choices. Seeds must say so per-entry, as the activity catalog's
  separate-controllership caveats already do.
- Do not vendor OTA snapshots (verbatim copyrighted terms) into the repo — cite the
  OTA version URL in `docs`, which is the durable citation OTA exists to provide.

---

## Recommended sequencing

| Priority | Dataset | Change | Size | Schema impact |
|---|---|---|---|---|
| 1 | DPV | `ropaExport` as DPV-aligned JSON-LD + vendored version-pinned snapshot; optional `concepts:` tags; seed tagging | v0.11 (already roadmapped) | additive |
| 2 | Open Terms Archive | vendor seed library with OTA-dated `docs` citations + honesty invariants; review-cadence note in SKILL.md | one minor release | additive (reference files only) |
| 3 | OPP-115 schema | notice↔register mapping table in `register-schema.md`; later a notice-coherence `--check` mode | table now, mode later | none, then additive |
| 4 | Privacy Law Corpus | authoring-time verification pass over overlay modules; note in source pools | doc-only | none |

All four respect the repo's standing invariants: schema v1 additive-only, no network at
runtime, semi-trusted-input hardening on any new load path, honesty rules
(explicit `unknown` > silent blank > invented value) extended — not relaxed — by every
imported or seeded value, and regression checks pinning each new behavior.
