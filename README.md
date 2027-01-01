# ropa-builder

Builds and maintains per-entity records of processing activities under Article 30 GDPR / UK GDPR:
a portable `register-<entity>.yaml` per legal entity, a gated validator, producible controller /
processor Word records, a W3C DPV-aligned JSON-LD export for interchange, and an
estimate-from-public-data mode that drafts a first-pass register from an organisation's public
web presence (everything tagged as assumption, nothing presented as fact). Companion to
`dpia-generator` — DPIA facts fold into the register with `imported:dpia` provenance and a
`dpia_ref` accountability link.

# Important

Every output from this Skill is a draft for attorney review — not legal advice, not a legal conclusion, not a substitute for a lawyer. This Skill may make review faster; it does not replace it.

This Skill does not represent the creator's legal positions: it is a tool. Where a Skill includes a checklist item, a suggested framework, a risk flag, or a characterization of case law or regulatory guidance, that is an aid to the reviewing attorney's own analysis, not a statement of the author's view of the law. The law in many of these areas is unsettled and evolving. The attorney using the Skill — not the Skill, and not the author — is responsible for the legal positions taken in their work product.

Outputs additionally self-identify in the rendered record itself (footer, cover line, and adoption
block) as AI-generated drafts that are not legal advice and are not adopted until a human reviews
and signs them.

## Legal currency

The legal statements in `references/` are working notes, and most have not been checked against an
official source. Tags show how far each one was checked: `[model knowledge — verify]`,
`[web search — verify]`, `[fetched — mirror <date>]` (full text read on a mirror of the official
document), or `[official publication]` (read at the official source). Check anything you rely on at its official source.

The first currency pass (2026-12-27) covered three entries of `references/guidance.md` and confirmed
11 statements on official pages. It did not cover the jurisdiction overlays.
The second pass (2026-12-31) covered GDPR Art. 30(5), which Regulation (EU) 2026/2835 replaces from
18 January 2027, and parts of the Brazil, China, Québec, Saudi, Swiss, Thai and Turkish modules. South
Africa and most other statements are still unchecked. `references/currency-log.md` lists what was
checked and what is open.

From the next pass on, the fetch results a pass relied on are committed beside its ledger, in
`references/currency-ledger/<date>.fetched/`, and `python3 scripts/check_currency_evidence.py` re-checks
every quoted passage against them. Pages from official sources are kept whole; pages from other
publishers are recorded by URL and checksum only. The two passes named above predate this and cannot
be re-checked.

## Quick start

```bash
pip install -r requirements.txt        # PyYAML, python-docx, openpyxl, defusedxml (Python 3.11+)

# validate a register (exit 0 = renderable; gaps listed as open questions)
python3 scripts/validate_register.py register-acme.yaml

# render the Word record(s) — add --format xlsx|both for a spreadsheet workbook,
# --activity id[,id] for a subset
python3 scripts/build_ropa.py register-acme.yaml --outdir out/ --format both

# migrate an existing spreadsheet RoPA in (--template writes the header layout)
python3 scripts/import_xlsx.py ropa.xlsx --out register-acme.yaml \
        --entity-name "Acme Ltd" --entity-contact "1 Way, Dublin"

# what changed between two register versions
python3 scripts/diff_register.py register-acme.yaml register-acme-v2.yaml

# export the register as DPV-aligned JSON-LD (machine-readable interchange)
python3 scripts/export_ropa.py register-acme.yaml --outdir out/

# fold a dpia-generator manifest into the register (writes a new copy)
python3 scripts/import_dpia.py dpia_manifest.json register-acme.yaml \
        --activity biotime-ta --out register-acme-v2.yaml

# self-test (run after modifying the skill; CI runs it on every push and PR)
python3 scripts/run_regression.py
```

Start a new register by copying `references/example-register.yaml` and replacing every
example value with your facts or the explicit value `unknown`.

## Layout

- `SKILL.md` — workflow, gates, delivery format
- `references/currency-log.md` — maintenance record of currency passes; not read during a skill run.
- `references/register-schema.md` — schema v1 field reference, exit codes, DPIA mapping table
- `references/example-register.yaml` — synthetic scaffold (also the regression baseline)
- `references/jurisdictions/` — overlay modules on a fixed skeleton, one per regime with a RoPA
  analog or a mandate worth negating: `br-lgpd` (LGPD Art. 37), `ch-fadp` (revFADP Art. 12),
  `cn-pipl` (event-driven records — no register mandate), `tr-kvkk` (Art. 16 VERBIS public
  registration), `sa-pdpl` (PDPL Art. 31), `th-pdpa` (PDPA ss. 39–40), `za-popia` (s. 17 via the
  public PAIA manual), `ca-qc-law25` (governance documentation — no register mandate)
- `references/seed-library/` — 20 pre-built activity seeds harvested from published RoPAs
  (`seeds.yaml`, 15 carrying validated DPV concept tags) plus the source catalog with grounding
  levels, the Reg. 2018/1725→GDPR basis translation table, and per-seed caveats
  (`seed-catalog.md`)
- `references/vendor-library/` — 11 vendor seeds for the `vendors:` registry (`vendors.yaml`)
  plus the catalog with honesty rules, sourcing tags, per-vendor caveats and Open Terms Archive
  change-tracking guidance (`vendor-catalog.md`)
- `references/dpv/` — vendored W3C DPV 2.1 concept snapshot (`dpv-concepts.yaml`, 1371
  concepts, CC BY 4.0, sha256-pinned) behind the optional `concepts:` annotation layer and the
  export; provenance and refresh procedure in `dpv-snapshot.md`
- `scripts/validate_register.py` — completeness (exit 1) and coherence (exit 3) gates, vendors
  registry, review-cadence warnings, `--strict`, `--json`
- `scripts/build_ropa.py` — renderer (docx + xlsx workbook, navigation index, `--activity`
  filter) + docx OOXML validation (exit 2 on rejection; xlsx reopen check likewise)
- `scripts/import_dpia.py` — scripted DPIA-manifest import: derived `dpia_ref`, import-conflict gate (exit 3), `--check` coherence mode
- `scripts/import_xlsx.py` — spreadsheet (xlsx/csv) import: `--template`, merge-conflict gate (exit 3), `--prefer register|sheet`, explicit-unknown scaffolding
- `scripts/diff_register.py` — register-vocabulary diff of two versions (`--json`, `--exit-code`)
- `scripts/export_ropa.py` — DPV-aligned JSON-LD export (ropaExport): mechanical mappings only,
  free text stays literal, written-file re-load gate (exit 2)
- `scripts/seed.py` — instantiates activity seeds and vendor seeds into a validated register (`--list`, `--seeds`, `--vendors`, `--into`) so the agent never reads the libraries to copy entries out
- `scripts/check_ooxml.py` — stdlib well-formedness check of every XML part in a .docx/.xlsx; the builder's fallback wherever the full OOXML validator is absent (CI), so validation never skips
- `CHANGELOG.md` — long-form release record (`SKILL.md` § Version is canonical)
- `scripts/check_currency_evidence.py` — re-checks each currency pass's ledger against the fetch results committed beside it (run by CI and by the regression suite)
- `scripts/run_regression.py` — 159-check regression suite (run by CI on every push/PR and weekly via `.github/workflows/regression.yml`)
- `requirements.txt` — runtime dependencies (PyYAML, python-docx, openpyxl, defusedxml), capped below the next major

## Security posture

Registers are semi-trusted input. The scripts hold these invariants (regression-pinned where
testable): every file the scripts write — registers, records, workbooks, exports — goes to an
exclusively created temp file and is swapped into place, never written through a symlink; every semi-trusted load (YAML register, xlsx/csv sheet, JSON DPIA manifest) goes through
one hardened loader — `yaml.safe_load`-based behind a 5 MB pre-parse size cap, refusing YAML
anchors/aliases (so a sub-kilobyte alias-expansion bomb cannot fan out to exhaust memory) and
converting non-UTF-8 and pathologically deep nesting into clean exit-1 errors rather than
tracebacks; register values treated strictly as data (python-docx escaping, xlsx formula-injection
neutralization by cell re-typing — the text itself is never altered — no eval/exec, no shell string
interpolation — subprocess uses list args); every written .docx passes an OOXML check — the full
validator where present, the bundled stdlib well-formedness check otherwise, never a skip; output
filenames pass an alphanumeric sanitizer with a safe fallback; output directory and validator path
are operator-set, never register-derived; no network access at runtime — the DPV concept snapshot
is vendored repo content loaded through the same hardened loader, and the JSON-LD export writes
plain JSON with no register-derived paths (its written file must re-load or the export exits 2).
Vendor pages, Open Terms Archive snapshots and privacy notices are consulted at authoring/update
time only and are untrusted content throughout. Dependencies: PyYAML,
python-docx, openpyxl and defusedxml from the standard index, stdlib otherwise.

Report vulnerabilities as `SECURITY.md` describes.

## License

MIT, see `LICENSE`. The W3C DPV concept snapshot in `references/dpv/` is CC BY 4.0, attributed to the
W3C Data Privacy Vocabularies and Controls Community Group (see `references/dpv/dpv-snapshot.md`).

## Changelog

See `CHANGELOG.md` — the long-form record of every release since v0.1.0. The `## Version` section of `SKILL.md` is canonical and summarizes the current release.
