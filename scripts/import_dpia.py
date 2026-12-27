#!/usr/bin/env python3
"""import_dpia.py — fold a dpia-generator manifest into a RoPA register (ropa-builder).

Usage:
    python3 import_dpia.py MANIFEST.json REGISTER.yaml --activity ID --out OUT.yaml
                           [--role controller|processor|joint] [--status planned|active]
                           [--screen TEXT] [--prefer register|manifest] [--json]
    python3 import_dpia.py MANIFEST.json REGISTER.yaml --activity ID --check [--json]

The dpia-generator's builder manifest (documented in that skill's
scripts/build_dpia.js header) is the machine-readable source for a DPIA's
structured facts. This script imports exactly the fields that are structured in
the manifest, and derives the rest of dpia_ref from the manifest's risk register
the same way the DPIA builder does — computed, never asserted:

  systemName                        -> activity name (scaffold only)
  date + docTitle initials          -> dpia_ref.file / dpia_ref.date
  riskRegister rows                 -> dpia_ref.residual_summary (derived ratings)
                                    -> dpia_ref.art36: true | false | "conditional"
  regulatorConclusions / "art36"    -> cross-checked against the derived answer

The Art. 30 substance (purposes, data subjects, recipients, retention,
transfers) lives in the manifest's narrative blocks and is NOT
machine-extractable — map it per the table in references/register-schema.md and
tag it imported:dpia there.

Exit codes:
    0  imported (or --check found no contradiction)
    1  input / schema error (bad manifest, unknown activity for --check or a
       scaffold without --role, --out equal to the register path, mismatched
       mitigated pair, oversized input, merged result fails validation)
    3  conflict / contradiction (import-conflict gate: a mapped value disagrees
       with the existing entry and no --prefer was given; --check found the
       register contradicting the manifest; the manifest's declared consultation
       conclusion disagrees with the answer derived from its own risk register)

Never mutates the register in place: the updated register is written to --out,
which must be a different path, and the written file is re-validated in-process.
"""

import argparse
import json
import os
import re
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Error: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(1)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_register import (  # noqa: E402
    validate, MAX_REGISTER_BYTES, RegisterInputError,
    load_capped_yaml, load_capped_json, dump_yaml, is_iso_date,
    write_validated_register, _is_unknown,
)

MAX_MANIFEST_BYTES = MAX_REGISTER_BYTES  # same 5 MB pre-parse cap, same reason

LEVELS = ("Low", "Medium", "High")
# likelihood x severity -> rating. Mirrors the dpia-generator's
# references/risk-matrix.md exactly (severity-weighted: no High dimension
# rates Low). Keep in lockstep with that skill's build_dpia.js MATRIX.
MATRIX = {
    "High":   {"Low": "Medium", "Medium": "High",   "High": "High"},
    "Medium": {"Low": "Low",    "Medium": "Medium", "High": "High"},
    "Low":    {"Low": "Low",    "Medium": "Low",    "High": "Medium"},
}
DEFAULT_DOC_TITLE = "DATA PROTECTION IMPACT ASSESSMENT"
# Output tiers (builder v5.0) and the default title each one carries. Keep in
# lockstep with that skill's build_dpia.js TIERS: a screening memo ships under
# its own title, so its default filename prefix is DSA_, not DPIA_.
TIER_DOC_TITLES = {"screening": "DPIA SCREENING ASSESSMENT",
                   "standard": None, "full": None}
# Regimes whose prior-consultation answer the DPIA builder derives from the
# risk register (its REGIMES entries with a derive function). Keep in lockstep
# with that skill's build_dpia.js REGIMES. Every one declared in the manifest
# is cross-checked; dpia_ref.art36 is imported only when a GDPR-family regime
# is in scope, since the register's field records the Art. 36 answer.
DERIVABLE_REGIMES = ("eu-gdpr", "uk-gdpr", "ke-dpa")
ART36_REGIMES = ("eu-gdpr", "uk-gdpr")
# DPIA-generator jurisdiction codes that the register spells differently.
DPIA_TO_REGISTER_CODES = {"ca-qc": "ca-qc-law25"}

CONTROLLER_UNKNOWNS = ["purposes", "data_subjects", "data_categories",
                       "recipients", "retention", "toms"]
PROCESSOR_UNKNOWNS = ["controllers", "processing_categories", "toms"]


def _fail(code, msg):
    print(f"import_dpia: {msg}", file=sys.stderr)
    sys.exit(code)


def _load_capped(path, kind, fmt):
    """Load `path` as `fmt` ('json' | 'yaml') under the shared hardened
    loaders (size cap, UTF-8, alias refusal for YAML, bounded nesting),
    mapping any input problem to a clean exit-1 error."""
    loader = load_capped_json if fmt == "json" else load_capped_yaml
    try:
        return loader(path, kind, MAX_MANIFEST_BYTES)
    except RegisterInputError as exc:
        _fail(1, str(exc))


def _norm_level(value, field, ctx):
    v = str(value).strip().capitalize() if value is not None else ""
    if v not in LEVELS:
        _fail(1, f"{ctx}: {field} must be one of {list(LEVELS)} (got {value!r})")
    return v


def derive_from_manifest(manifest, screen=None):
    """Return (dpia_ref_dict, warnings). Exits on schema errors / incoherence."""
    warnings = []
    if not isinstance(manifest, dict):
        _fail(1, "manifest root must be a JSON object")
    system = manifest.get("systemName")
    if not isinstance(system, str) or not system.strip():
        _fail(1, 'manifest "systemName" is required')
    date = manifest.get("date")
    if not is_iso_date(date):
        _fail(1, f'manifest "date" must be a real YYYY-MM-DD calendar date (got {date!r})')

    tier = manifest.get("tier")
    if tier is not None and not (isinstance(tier, str) and tier in TIER_DOC_TITLES):
        _fail(1, f'manifest "tier" must be {"|".join(TIER_DOC_TITLES)} (got {tier!r})')

    # Filename: mirror the builder — outputFilename basename when usable, else
    # <title initials, capped at 8>_<sanitized systemName, capped at 80>_<date>.docx.
    named = manifest.get("outputFilename")
    named = os.path.basename(named) if isinstance(named, str) and named else ""
    # The builder (since v4.4.3) only honours a plain .docx name: no control or bidi
    # characters, not a dotfile; anything else falls back to the default.
    if not re.match(r"^[^\x00-\x1f‎‏‪-‮⁦-⁩.]"
                    r"[^\x00-\x1f‎‏‪-‮⁦-⁩]*\.docx$",
                    named, re.IGNORECASE):
        named = ""
    if not named:
        title = str(manifest.get("docTitle") or TIER_DOC_TITLES.get(tier)
                    or DEFAULT_DOC_TITLE)
        # Only the title proper counts: a parenthetical, or a subtitle after
        # a dash or colon ("... (DPIA) — Quebec Law 25"), adds no initials.
        proper = re.split(r"\s[—–-]\s|:", re.sub(r"\([^)]*\)", "", title))[0]
        prefix = "".join(w[0] for w in re.findall(r"[A-Za-z]+", proper)).upper()[:8] or "DPIA"
        # One leading and one trailing underscore go, then the 80-character
        # cap; a name with no Latin letters or digits falls back to "Document".
        safe = re.sub(r"^_|_$", "", re.sub(r"[^A-Za-z0-9]+", "_", system))[:80] \
            or "Document"
        named = f"{prefix}_{safe}_{date}.docx"

    # Risk register: derive each row's residual (and post-mitigation) rating
    # from likelihood x severity, then the tri-state consultation answer —
    # exactly the DPIA builder's rules. Computed, never asserted.
    rows = []
    blocks = manifest.get("blocks") or []
    if not isinstance(blocks, list):
        _fail(1, 'manifest "blocks" must be a list')
    for b in blocks:
        if isinstance(b, dict) and b.get("type") == "riskRegister":
            if b.get("rows") is not None and not isinstance(b.get("rows"), list):
                _fail(1, "riskRegister rows must be a list of objects")
            for i, r in enumerate(b.get("rows") or []):
                if not isinstance(r, dict):
                    _fail(1, "riskRegister rows must be objects")
                rid = str(r.get("id") or f"R{i + 1}")  # the builder's default id
                ctx = f"risk {rid}"
                # Residual scores default to the inherent ones when absent
                # or null, exactly as the builder resolves them.
                rl = r.get("residualLikelihood")
                rs = r.get("residualSeverity")
                rl = _norm_level(r.get("likelihood") if rl is None else rl,
                                 "residualLikelihood", ctx)
                rs = _norm_level(r.get("severity") if rs is None else rs,
                                 "residualSeverity", ctx)
                has_ml = r.get("mitigatedLikelihood") is not None
                has_ms = r.get("mitigatedSeverity") is not None
                if has_ml != has_ms:
                    _fail(1, f"{ctx}: mitigatedLikelihood and mitigatedSeverity "
                             f"must be stated together or not at all")
                mitigated = None
                if has_ml:
                    ml = _norm_level(r["mitigatedLikelihood"], "mitigatedLikelihood", ctx)
                    ms = _norm_level(r["mitigatedSeverity"], "mitigatedSeverity", ctx)
                    mitigated = MATRIX[ml][ms]
                rows.append({"id": rid, "residual": MATRIX[rl][rs],
                             "mitigated": mitigated})

    derived_art36 = None
    residual_summary = None
    if rows:
        highs = [r for r in rows if r["residual"] == "High"]
        if not highs:
            derived_art36 = False
        elif all(r["mitigated"] and r["mitigated"] != "High" for r in highs):
            derived_art36 = "conditional"
        else:
            derived_art36 = True
        counts = {lvl: sum(1 for r in rows if r["residual"] == lvl) for lvl in LEVELS}
        parts = []
        for lvl in ("High", "Medium", "Low"):
            if counts[lvl]:
                ids = f" ({', '.join(r['id'] for r in rows if r['residual'] == lvl)})" \
                    if lvl == "High" else ""
                parts.append(f"{counts[lvl]} {lvl}{ids}")
        residual_summary = "residual risks: " + ", ".join(parts) + \
            " — derived from the DPIA risk register"
        if derived_art36 == "conditional":
            residual_summary += ("; every High residual falls below High "
                                 "post-mitigation (conditional Art. 36 pathway)")

    # Cross-check the manifest's declared consultation conclusions against the
    # derived answer. A disagreement means the manifest is internally
    # incoherent (the DPIA builder would refuse to build it) — never import
    # from it; fix the DPIA first.
    # Mirror the builder's resolution: only regimes declared in the manifest's
    # "jurisdictions" count; a null conclusion is undeclared; the legacy "art36"
    # alias fills only declared derivable regimes with no explicit entry.
    juris = manifest.get("jurisdictions")
    if not isinstance(juris, list) or not juris:
        juris = ["eu-gdpr"]
    if not all(isinstance(c, str) for c in juris):
        _fail(1, 'manifest "jurisdictions" must be a list of regime code strings')
    in_scope = [c for c in DERIVABLE_REGIMES if c in juris]
    declared = {}
    rc = manifest.get("regulatorConclusions")
    if isinstance(rc, dict):
        for code in in_scope:
            entry = rc.get(code)
            if isinstance(entry, dict) and entry.get("priorConsultation") is not None:
                declared[code] = entry["priorConsultation"]
    if manifest.get("art36") is not None:
        for code in in_scope:
            declared.setdefault(code, manifest["art36"])
    # A declared conclusion is only ever the builder's tri-state. With no risk
    # register to derive from it would otherwise be copied verbatim into
    # dpia_ref.art36 — "maybe later" is not a consultation answer.
    for code, val in declared.items():
        if not (isinstance(val, bool) or val == "conditional"):
            _fail(1, f"manifest declares a consultation conclusion for {code} that "
                     f"is not true, false or \"conditional\" (got {val!r})")
    if derived_art36 is not None:
        clashes = [f"{code}: declared {val!r} != derived {derived_art36!r}"
                   for code, val in declared.items() if val != derived_art36]
        if clashes:
            _fail(3, "manifest declares a consultation conclusion its own risk "
                     "register contradicts — fix the DPIA, then re-import:\n  "
                  + "\n  ".join(clashes))
    if derived_art36 is not None:
        art36 = derived_art36
    else:
        # Without a risk register the answer comes from a declaration — and
        # only an EU or UK GDPR declaration is an Art. 36 answer (a Kenyan
        # s. 31 conclusion is not). Two GDPR declarations that disagree leave
        # no single answer to record.
        gdpr = {c: v for c, v in declared.items() if c in ART36_REGIMES}
        if len(set(map(repr, gdpr.values()))) > 1:
            _fail(3, "manifest declares different consultation conclusions for "
                     "EU and UK GDPR and has no risk register to derive from — "
                     "dpia_ref.art36 holds one answer; record the regimes' "
                     "positions in the DPIA and re-import:\n  "
                     + "\n  ".join(f"{c}: {v!r}" for c, v in gdpr.items()))
        art36 = next(iter(gdpr.values())) if gdpr else None
    if not any(c in juris for c in ART36_REGIMES):
        if art36 is not None:
            warnings.append("DPIA declares no EU/UK GDPR regime — its "
                            "consultation answer is not an Art. 36 answer, so "
                            "dpia_ref.art36 not imported")
        art36 = None
    elif art36 is None:
        warnings.append("manifest has no risk register and no declared "
                        "consultation conclusion — dpia_ref.art36 not imported")

    ref = {"file": named, "date": date}
    if screen:
        ref["screen"] = screen
    if residual_summary:
        ref["residual_summary"] = residual_summary
    if art36 is not None:
        ref["art36"] = art36
    return system, ref, warnings


def _empty_name(value):
    return value is None or (isinstance(value, str) and not value.strip())


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("manifest")
    ap.add_argument("register")
    ap.add_argument("--activity", required=True, help="register activity id to import into")
    ap.add_argument("--out", help="path for the updated register copy (import mode)")
    ap.add_argument("--check", action="store_true",
                    help="coherence check only — compare the existing entry's "
                         "dpia_ref against the manifest; write nothing")
    ap.add_argument("--role", choices=["controller", "processor", "joint"],
                    help="role when scaffolding a new activity")
    ap.add_argument("--status", choices=["planned", "active"], default="planned",
                    help="status when scaffolding (default planned — a DPIA "
                         "assesses new or modified processing)")
    ap.add_argument("--screen", help="the DPIA's Art. 35 triggering conclusion "
                                     "(narrative in the manifest, so stated here)")
    ap.add_argument("--prefer", choices=["register", "manifest"],
                    help="resolve import conflicts in the stated direction "
                         "(default: stop with exit 3 and show the diff)")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    args = ap.parse_args()
    if args.check == bool(args.out):
        _fail(1, "exactly one of --out (import) or --check is required")

    manifest = _load_capped(args.manifest, "manifest", "json")
    system, ref, warnings = derive_from_manifest(manifest, screen=args.screen)
    reg = _load_capped(args.register, "register", "yaml")
    if not isinstance(reg, dict) or not isinstance(reg.get("activities"), list):
        _fail(1, "register must be a mapping with an activities list")

    # DPIA regimes the register does not declare are a counsel-side flag.
    reg_juris = reg.get("jurisdictions", ["eu-gdpr"])
    man_juris = manifest.get("jurisdictions", ["eu-gdpr"])
    if isinstance(man_juris, list) and isinstance(reg_juris, list):
        if not all(isinstance(c, str) for c in man_juris):
            _fail(1, 'manifest "jurisdictions" must be a list of regime code strings')
        extra = [c for c in man_juris
                 if DPIA_TO_REGISTER_CODES.get(c, c) not in reg_juris]
        if extra:
            warnings.append(
                f"DPIA covers regime(s) the register does not declare: "
                f"{', '.join(map(str, extra))} — the register records the GDPR "
                f"spine only; note the coverage gap in the delivery summary")

    act = next((a for a in reg["activities"]
                if isinstance(a, dict) and a.get("id") == args.activity), None)

    report = {"activity": args.activity, "derived_dpia_ref": ref,
              "conflicts": [], "resolutions": [], "warnings": warnings}

    if args.check:
        if act is None:
            _fail(1, f"--check: no activity {args.activity!r} in the register")
        existing = act.get("dpia_ref")
        existing = existing if isinstance(existing, dict) else {}
        clashes = [
            {"field": f"dpia_ref.{k}", "register": existing[k], "manifest": v}
            for k, v in ref.items()
            if k in existing and existing[k] != v
        ]
        report["conflicts"] = clashes
        if args.json:
            print(json.dumps(report, indent=2, default=str))
        if clashes:
            for c in clashes:
                print(f"CONTRADICTION: {c['field']}: register has "
                      f"{c['register']!r}, manifest derives {c['manifest']!r}",
                      file=sys.stderr)
            print("import_dpia: the register contradicts the DPIA on the same "
                  "activity — decide which is wrong and fix that one",
                  file=sys.stderr)
            sys.exit(3)
        if not existing:
            # stderr: under --json, stdout carries only the JSON report.
            print(f"note: activity {args.activity!r} has no dpia_ref recorded — "
                  f"run an import (--out) to add it",
                  file=sys.stderr if args.json else sys.stdout)
        elif not args.json:
            print(f"coherent: {args.activity} dpia_ref matches the manifest "
                  f"({len(ref)} field(s) compared)")
        sys.exit(0)

    # ---- import mode ------------------------------------------------------
    out_path = Path(args.out)
    if out_path.resolve() == Path(args.register).resolve():
        _fail(1, "--out must differ from the register path — never mutate the "
                 "user's register in place (write a new copy)")
    if out_path.resolve() == Path(args.manifest).resolve():
        _fail(1, "--out must differ from the manifest path — the import must "
                 "not overwrite its own input")

    written_fields = []
    if act is None:
        if not args.role:
            _fail(1, f"activity {args.activity!r} not found — pass --role to "
                     f"scaffold a new entry (mandatory Art. 30 fields are "
                     f"filled with explicit 'unknown')")
        act = {"id": args.activity, "name": system, "role": args.role,
               "status": args.status, "provenance": "imported:dpia"}
        fields = list(CONTROLLER_UNKNOWNS if args.role in ("controller", "joint")
                      else PROCESSOR_UNKNOWNS)
        if args.role == "joint":
            fields.append("joint_controllers")
        for f in fields:
            act[f] = "unknown"
        act["dpia_ref"] = ref
        reg["activities"].append(act)
        report["scaffolded"] = True
        written_fields = ["(new entry)"]
    else:
        # Import-conflict gate: a mapped value that disagrees with the existing
        # entry stops the run — never silently overwrite either source.
        existing_ref = act.get("dpia_ref")
        existing_ref = dict(existing_ref) if isinstance(existing_ref, dict) else {}
        conflicts = []
        if act.get("name") and not _is_unknown(act["name"]) and act["name"] != system:
            conflicts.append({"field": "name", "register": act["name"],
                              "manifest": system})
        for k, v in ref.items():
            if k in existing_ref and existing_ref[k] != v:
                conflicts.append({"field": f"dpia_ref.{k}",
                                  "register": existing_ref[k], "manifest": v})
        if conflicts and not args.prefer:
            report["conflicts"] = conflicts
            if args.json:
                print(json.dumps(report, indent=2, default=str))
            for c in conflicts:
                print(f"CONFLICT: {c['field']}: register has {c['register']!r}, "
                      f"manifest derives {c['manifest']!r}", file=sys.stderr)
            print("import_dpia: import-conflict gate — ask which value governs, "
                  "then re-run with --prefer register|manifest (nothing was "
                  "written)", file=sys.stderr)
            sys.exit(3)
        # dpia_ref is one DPIA's citation: its keys must never mix two
        # assessments. Keys merge one by one only when the register already
        # cites this same DPIA (same file and date) or none at all.
        same_dpia = all(existing_ref.get(k) == ref.get(k) for k in ("file", "date")) \
            or not existing_ref
        ref_conflict = any(c["field"].startswith("dpia_ref.") for c in conflicts)
        for c in conflicts:
            keep = "register" if args.prefer == "register" else "manifest"
            report["resolutions"].append({**c, "kept": keep})
        if args.prefer == "manifest" and any(c["field"] == "name" for c in conflicts):
            act["name"] = system
            written_fields.append("name")
        if _is_unknown(act.get("name")) or _empty_name(act.get("name")):
            act["name"] = system
            written_fields.append("name")
        if ref_conflict and args.prefer == "manifest":
            # Replace the citation whole: a key the new DPIA does not produce
            # (an old residual_summary or art36) must not survive next to the
            # new file and date. A --screen not passed again is kept only for
            # the same DPIA.
            new_ref = dict(ref)
            if same_dpia and "screen" in existing_ref and "screen" not in new_ref:
                new_ref["screen"] = existing_ref["screen"]
            written_fields.extend(f"dpia_ref.{k}" for k in new_ref
                                  if existing_ref.get(k) != new_ref[k])
            written_fields.extend(f"dpia_ref.{k} (removed)" for k in existing_ref
                                  if k not in new_ref)
            existing_ref = new_ref
        elif same_dpia:
            for k, v in ref.items():
                if k not in existing_ref:
                    existing_ref[k] = v
                    written_fields.append(f"dpia_ref.{k}")
        # else: --prefer register on a different DPIA keeps the register's
        # citation whole and adds nothing from the manifest.
        act["dpia_ref"] = existing_ref
        if written_fields:
            fp = act.get("field_provenance")
            fp = dict(fp) if isinstance(fp, dict) else {}
            if any(f.startswith("dpia_ref") for f in written_fields):
                fp["dpia_ref"] = "imported:dpia"
            if "name" in written_fields:
                fp["name"] = "imported:dpia"
            act["field_provenance"] = fp

    # The merged register must still validate — an import that breaks the
    # register is an error, not a delivery, and must leave no file behind.
    try:
        errors, contradictions, gaps, val_warnings, written = \
            write_validated_register(out_path, reg)
    except RegisterInputError as exc:
        _fail(1, str(exc))
    report["validation"] = {"errors": errors, "contradictions": contradictions,
                            "gaps": len(gaps), "warnings": val_warnings}
    if written:
        report["wrote"] = str(out_path)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    if errors or contradictions:
        for e in errors:
            print(f"ERROR: merged register failed validation: {e}", file=sys.stderr)
        for c in contradictions:
            print(f"CONTRADICTION: merged register: {c}", file=sys.stderr)
        print("import_dpia: nothing was written", file=sys.stderr)
        sys.exit(1 if errors else 3)
    if not args.json:
        if report.get("scaffolded"):
            what = "scaffolded new entry"
        elif written_fields:
            what = f"updated {', '.join(written_fields)}"
        elif report["resolutions"]:
            what = "kept register values on conflict"
        else:
            what = "updated nothing (already coherent)"
        print(f"imported {Path(args.manifest).name} -> {args.activity}: {what}")
        for r in report["resolutions"]:
            print(f"resolved: {r['field']} kept {r['kept']} value "
                  f"({r['register']!r} vs {r['manifest']!r})")
        for w in warnings:
            print(f"WARNING (counsel-side): {w}", file=sys.stderr)
        print(f"wrote {out_path}")
    sys.exit(0)


if __name__ == "__main__":
    main()
