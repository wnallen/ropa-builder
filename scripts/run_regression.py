#!/usr/bin/env python3
"""run_regression.py — regression suite for ropa-builder.

Each case mutates the known-good example register and asserts the validator's
exit code (and, for the happy path, a full build with OOXML validation).
Run from the skill root:  python3 scripts/run_regression.py
"""

import copy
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


def m_joint_without_joint_controllers(reg):
    reg["activities"][0]["role"] = "joint"


def m_uncovered_jurisdiction(reg):
    reg["jurisdictions"] = ["eu-gdpr", "br-lgpd"]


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
    ("art49-derogation-warns-not-errors", m_art49_mechanism, [], 0),
    ("nonstring-entity-name-rejected", m_nonstring_entity_name, [], 1),
    ("transfers-nonlist-rejected-cleanly", m_transfers_nonlist, [], 1),
    ("field-provenance-nonmapping-rejected-cleanly", m_field_provenance_nonmapping, [], 1),
    ("concrete-limit-with-vague-wording-passes", m_concrete_limit_vague_wording, [], 0),
    ("mechanism-list-accepted", m_mechanism_list, [], 0),
    ("mechanism-list-bad-element-rejected", m_mechanism_list_bad_element, [], 1),
    ("transfer-recipient-bad-type-rejected", m_transfer_recipient_bad_type, [], 1),
]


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
    # build_ropa deliberately skips OOXML validation (with a warning) when the
    # external validator cannot launch — the suite mirrors that: full PASS when
    # the validator ran, SKIP-as-pass when the environment lacks it.
    validator_skipped = (
        "docx validator cannot run" in proc.stderr
        or "docx validator not found" in proc.stderr
    )
    both = (
        proc.returncode == 0
        and "Controller" in proc.stdout
        and "Processor" in proc.stdout
        and (validator_skipped or proc.stdout.count("docx validation passed") == 2)
    )
    label = "build-example-both-records-ooxml-validated"
    if both and validator_skipped:
        label += " (OOXML check SKIPPED: validator unavailable in this environment)"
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
        and "planned" in text                     # non-active status still shown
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


def main():
    failures = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp = Path(tmpdir)
        for name, mutation, extra, expected in CASES:
            if not run_case(name, mutation, extra, expected, tmp):
                failures += 1
        if not run_build(tmp):
            failures += 1
        if not run_seed_checks(tmp):
            failures += 1
    total = len(CASES) + 9 + 2
    # run_build prints nine named checks and run_seed_checks two; a False
    # return counts once here but each failed check is already reported
    # PASS/FAIL by name above.
    if failures:
        print("\nFAILURES present — see FAIL lines above")
    else:
        print(f"\nall of {total} named checks passed")
    sys.exit(1 if failures else 0)


if __name__ == "__main__":
    main()
