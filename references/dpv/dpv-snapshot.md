# DPV Snapshot — provenance and usage

`dpv-concepts.yaml` is a vendored, version-pinned snapshot of the W3C Data Privacy
Vocabulary (DPV), maintained by the W3C Data Privacy Vocabularies and Controls
Community Group (DPVCG). It exists so the optional `concepts:` annotation layer and
the `export_ropa.py` JSON-LD export can validate DPV tags **offline** — the scripts
never fetch at runtime (Security Posture).

## What the snapshot is — and is not

The snapshot is an **interoperability vocabulary**, not a source of facts. Tagging an
activity with `dpv:PersonnelHiring` never substitutes for stating the purpose in the
user's own words — the free-text field remains the record; the tag is a
machine-readable annotation for export and cross-tool interchange. Never coerce a
stated fact into the nearest DPV concept: an activity with no good concept match
simply carries no tag (the export emits the literal text either way). The
never-fabricate rule applies to tags exactly as to values — the model proposes tags
only where the mapping is obvious, and the user's confirmation governs.

## Coverage (three modules)

| Prefix | Namespace | Source file (w3c/dpv repo, 2.1 release tree) |
|---|---|---|
| `dpv` | `https://w3id.org/dpv#` | `2.1/dpv/dpv.csv` — core: purposes, processing, TOMs, legal-basis families, entities, data subjects |
| `pd` | `https://w3id.org/dpv/pd#` | `2.1/pd/pd.csv` — personal-data categories |
| `eu-gdpr` | `https://w3id.org/dpv/legal/eu/gdpr#` | `2.1/legal/eu/gdpr/eu-gdpr.csv` — GDPR Art. 5–6/9 legal bases, Chapter V transfer bases (A45-3, A46-2-*, A49-1-*), rights |

Classes only (1371 concepts); properties used by the export are hard-coded there.
Other DPV extensions (tech, risk, loc, ai, other legal-* modules) are **not
vendored**: a tag outside these three namespaces fails validation — the coverage
posture matches jurisdictions ("never silently pretend coverage"). Extend coverage
by adding the module's CSV to the refresh procedure below, never by hand-adding
concepts.

## Category vocabulary

Each concept carries a `category`, derived mechanically: the CSV's `dpvtype` column
(the DPVCG's own top-type assignment) first, then the broader/subclass chain walked
to a family root. Categories: `purpose`, `processing`, `personal-data`,
`data-subject`, `legal-basis`, `tom`, `entity`, `other`. The validator uses them to
check that a tag sits in the right family for its register field (a legal basis
tagged under `purposes` is an authoring error); `other` covers concepts outside the
seven families (statuses, notices, locations…) and draws a counsel-side warning
rather than an error when tagged.

## Provenance pin

- Fetched 2026-08-25 from `raw.githubusercontent.com/w3c/dpv/master/` (the official
  DPVCG development repo; the `w3id.org/dpv` and `w3c.github.io/dpv` canonical hosts
  were unreachable from the build environment — same-mirror caveat as
  `references/guidance.md` sources). The `2.1/` tree is the frozen 2.1 release
  directory.
- The `sources` block in `dpv-concepts.yaml` records the sha256 of each fetched CSV;
  `dpv_version` and `fetched` pin the release and date.
- License: **CC BY 4.0**, attribution to the W3C DPVCG — compatible with vendoring;
  this note is the attribution.

## Refresh procedure (maintenance, not runtime)

1. Fetch the three CSVs from the release tree for the target version.
2. Regenerate: classes only; CURIE keys from the namespaces table; category =
   dpvtype-first, then broader-chain walk to the family roots
   (`Purpose`, `Processing`, `PersonalData`/`SpecialCategoryPersonalData`/
   `SensitivePersonalData`, `DataSubject`/`HumanSubject`, `LegalBasis`,
   `TechnicalOrganisationalMeasure`/`TechnicalMeasure`/`OrganisationalMeasure`/
   `PhysicalMeasure`, `Entity`); everything else `other`.
3. Update `dpv_version`, `fetched`, `sources` sha256s; run the regression suite
   (the concepts checks lint the snapshot's shape and the example tags against it).
4. A version bump that removes or re-categorizes concepts can invalidate existing
   registers' tags — treat it as a breaking change and say so in the changelog.
