#!/usr/bin/env python3
"""validate_register.py — validate a per-entity RoPA register YAML (ropa-builder).

Usage:
    python3 validate_register.py REGISTER.yaml [--strict] [--json]

Exit codes:
    0  valid (gaps may exist unless --strict)
    1  input / schema / completeness error (missing file, bad YAML, missing
       mandatory field for the entry's role, unsupported schema_version)
    3  coherence contradiction (field present but self-contradictory:
       third-country recipient with no transfer entry; a retention "limit"
       that states no actual limit and no criteria)

With --strict, open gaps (explicit "unknown" values) also exit 1.
--json prints a machine-readable report to stdout (errors, contradictions, gaps,
warnings). Warnings are counsel-side flags (e.g. an Art. 49 derogation used as a
transfer mechanism, per EDPB Guidelines 2/2018's restrictive/occasional reading)
— they never change the exit code and are never rendered into the record.
"""

import argparse
import json
import os
import re
import sys

MAX_REGISTER_BYTES = 5 * 1024 * 1024  # size cap before parse (YAML alias-expansion DoS)

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Error: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(1)

SCHEMA_VERSIONS = {1}
# Jurisdiction registry (dpia-generator pattern). The register always records
# on the GDPR spine (the Art. 30 field set); overlay regimes with a RoPA
# analog are accepted and routed to their references/jurisdictions/<code>.md
# module via a counsel-side warning, so the divergences get read instead of
# silently absorbed. A code not in this registry is NOT covered — hard error:
# record on the GDPR spine and flag the coverage gap in the delivery summary;
# never silently pretend coverage.
REGIMES = {
    "eu-gdpr": {"label": "EU GDPR", "overlay": False},
    "uk-gdpr": {"label": "UK GDPR", "overlay": False},
    "br-lgpd": {
        "label": "Brazil LGPD (Art. 37)", "overlay": True,
        "note": "records duty binds controller AND operator, 'especially' for "
                "legitimate-interest processing (record the Art. 7/11 basis); "
                "ANPD small-agents simplified regime replaces the Art. 30(5) "
                "screen; GDPR mechanism slugs do not name LGPD transfer "
                "instruments — record the Brazil-leg instrument in docs",
    },
    "ch-fadp": {
        "label": "Switzerland revFADP (Art. 12)", "overlay": True,
        "note": "exemption is <250 employees + low-risk processing (DPO "
                "Art. 24) — broader than Art. 30(5); Federal Council adequacy "
                "list governs (incl. Swiss–US DPF since 2024-09-15), not "
                "the EU list; dpo maps to the Art. 10 advisor (voluntary — "
                "'none' is lawful)",
    },
}
ROLES = {"controller", "processor", "joint"}
STATUSES = {"active", "planned", "retired"}
PROVENANCE = re.compile(r"^(stated|assumed|imported:[a-z0-9-]+)$")
TRANSFER_MECHANISMS = re.compile(
    r"^(adequacy|dpf|sccs|bcrs|art49-[a-z0-9-]+|idta|uk-addendum|unknown)$"
)
# A retention "limit" that states no actual limit.
VAGUE_RETENTION = re.compile(
    r"as long as|as needed|necessary|indefinite|tbd|to be determined|until no longer",
    re.IGNORECASE,
)
# A concrete period anywhere in the limit ("6 months", "7 years") defeats the
# vagueness flag — "7 years as necessary for tax law" states an actual limit.
CONCRETE_PERIOD = re.compile(
    r"\d+\s*(?:calendar\s+|business\s+|working\s+)?(?:hour|day|week|month|year)s?\b",
    re.IGNORECASE,
)
UNKNOWN = re.compile(r"^\s*unknown\s*$", re.IGNORECASE)

# Mandatory activity fields per role (Art. 30(1) for controller/joint, 30(2) for processor).
CONTROLLER_FIELDS = [
    "purposes", "data_subjects", "data_categories", "recipients", "retention", "toms",
]
PROCESSOR_FIELDS = ["controllers", "processing_categories", "toms"]


def _is_unknown(value):
    return isinstance(value, str) and UNKNOWN.match(value)


def _walk_gaps(node, path, gaps):
    if _is_unknown(node):
        gaps.append(path)
    elif isinstance(node, dict):
        for k, v in node.items():
            _walk_gaps(v, f"{path}.{k}", gaps)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_gaps(v, f"{path}[{i}]", gaps)


def _empty(value):
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (list, dict)) and len(value) == 0:
        return True
    return False


def validate(register_path):
    """Return (errors, contradictions, gaps, warnings, register_dict_or_None)."""
    errors, contradictions, gaps, warnings = [], [], [], []
    try:
        if os.path.getsize(register_path) > MAX_REGISTER_BYTES:
            return [f"register exceeds {MAX_REGISTER_BYTES} bytes — refusing to parse"], [], [], [], None
        with open(register_path, "r", encoding="utf-8") as fh:
            reg = yaml.safe_load(fh)
    except FileNotFoundError:
        return [f"file not found: {register_path}"], [], [], [], None
    except OSError as exc:
        return [f"cannot read register: {exc}"], [], [], [], None
    except yaml.YAMLError as exc:
        return [f"YAML parse error: {exc}"], [], [], [], None
    if not isinstance(reg, dict):
        return ["register root must be a mapping"], [], [], [], None

    if reg.get("schema_version") not in SCHEMA_VERSIONS:
        errors.append(
            f"schema_version must be one of {sorted(SCHEMA_VERSIONS)} "
            f"(got {reg.get('schema_version')!r})"
        )

    # --- entity block ------------------------------------------------------
    entity = reg.get("entity")
    if not isinstance(entity, dict):
        errors.append("missing entity block")
        entity = {}
    for field in ("name", "contact"):
        if _empty(entity.get(field)):
            errors.append(f"entity.{field} is mandatory (Art. 30(1)(a) / 30(2)(a))")
    if not _empty(entity.get("name")) and not isinstance(entity.get("name"), str):
        errors.append("entity.name must be a string (it seeds output filenames)")
    # dpo / representative: mandatory keys, but "none" / "not_required" are
    # valid values — the record must state the position, not leave it blank.
    for field in ("dpo", "representative"):
        if field not in entity:
            errors.append(
                f"entity.{field} must be present — use the string 'none' or "
                f"'not_required' if not designated"
            )

    juris = reg.get("jurisdictions", ["eu-gdpr"])
    if not isinstance(juris, list) or not juris:
        errors.append("jurisdictions must be a non-empty list")
        juris = []
    for code in juris:
        if code not in REGIMES:
            errors.append(
                f"jurisdiction {code!r} not covered (registry: "
                f"{', '.join(REGIMES)}) — record it on the GDPR spine and flag "
                f"the coverage gap in the delivery summary; never pretend coverage"
            )
        elif REGIMES[code]["overlay"]:
            warnings.append(
                f"regime {code} declared: the register records on the GDPR spine — "
                f"read references/jurisdictions/{code}.md before intake and delivery. "
                f"{REGIMES[code]['note']}. (Counsel-side flag: not rendered into "
                f"the record.)"
            )

    # --- activities --------------------------------------------------------
    activities = reg.get("activities")
    if not isinstance(activities, list) or not activities:
        errors.append("activities must be a non-empty list")
        activities = []

    seen_ids = set()
    for idx, act in enumerate(activities):
        where = f"activities[{idx}]"
        if not isinstance(act, dict):
            errors.append(f"{where}: must be a mapping")
            continue
        aid = act.get("id")
        where = f"activities[{idx}] ({aid or 'no id'})"
        if _empty(aid):
            errors.append(f"{where}: id is mandatory")
        elif aid in seen_ids:
            errors.append(f"{where}: duplicate id {aid!r}")
        else:
            seen_ids.add(aid)
        if _empty(act.get("name")):
            errors.append(f"{where}: name is mandatory")

        role = act.get("role")
        if role not in ROLES:
            errors.append(f"{where}: role must be one of {sorted(ROLES)}")
            continue
        if act.get("status") not in STATUSES:
            errors.append(f"{where}: status must be one of {sorted(STATUSES)}")

        prov = act.get("provenance", "stated")
        if not (isinstance(prov, str) and PROVENANCE.match(prov)):
            errors.append(
                f"{where}: provenance must be stated | assumed | imported:SOURCE"
            )
        fp = act.get("field_provenance")
        if fp is not None and not isinstance(fp, dict):
            errors.append(f"{where}: field_provenance must be a mapping of field → tag")
        else:
            for fname, fprov in (fp or {}).items():
                if not (isinstance(fprov, str) and PROVENANCE.match(fprov)):
                    errors.append(f"{where}: field_provenance.{fname} invalid tag {fprov!r}")

        required = CONTROLLER_FIELDS if role in ("controller", "joint") else PROCESSOR_FIELDS
        for field in required:
            if _empty(act.get(field)):
                errors.append(
                    f"{where}: {field} is mandatory for role {role} — "
                    f"use the explicit value 'unknown' if genuinely unknown"
                )
        if role == "joint" and _empty(act.get("joint_controllers")):
            errors.append(f"{where}: joint_controllers is mandatory for role joint")

        # Special-category flag => basis note required (conditional completeness).
        special = []
        for dc in act.get("data_categories") or []:
            if isinstance(dc, dict) and dc.get("special_category") in ("art9", "art10"):
                special.append(dc.get("name", "?"))
        if special and _empty(act.get("special_category_basis")):
            errors.append(
                f"{where}: data categories {special} are flagged art9/art10 but "
                f"special_category_basis is missing"
            )

        # Retention coherence (controller/joint only).
        retention = act.get("retention")
        if role in ("controller", "joint") and isinstance(retention, dict):
            limit, criteria = retention.get("limit"), retention.get("criteria")
            if _empty(limit) and _empty(criteria):
                errors.append(
                    f"{where}: retention needs a limit or criteria (Art. 30(1)(f))"
                )
            elif (
                isinstance(limit, str)
                and VAGUE_RETENTION.search(limit)
                and not CONCRETE_PERIOD.search(limit)
                and not _is_unknown(limit)
                and _empty(criteria)
            ):
                contradictions.append(
                    f"{where}: retention.limit {limit!r} states no actual limit and no "
                    f"criteria are given — state a period, state the criteria, or use "
                    f"the explicit value 'unknown'"
                )
        elif role in ("controller", "joint") and not _empty(retention) and not _is_unknown(retention):
            errors.append(f"{where}: retention must be a mapping with limit/criteria")

        # Transfer coherence: any third-country recipient needs a transfer entry.
        third_country = [
            r.get("name", "?")
            for r in act.get("recipients") or []
            if isinstance(r, dict) and r.get("third_country") is True
        ]
        transfers = act.get("transfers", "none")
        transfers_shape_ok = (
            transfers in (None, "none")
            or _is_unknown(transfers)
            or isinstance(transfers, list)
        )
        if not transfers_shape_ok:
            errors.append(
                f"{where}: transfers must be 'none', 'unknown', or a list of "
                f"mappings (got {type(transfers).__name__})"
            )
        has_transfers = isinstance(transfers, list) and len(transfers) > 0
        if third_country and not has_transfers and transfers_shape_ok:
            contradictions.append(
                f"{where}: recipients {third_country} are flagged third_country but "
                f"transfers is {transfers!r} — add a transfers entry per destination "
                f"(use mechanism: unknown when the safeguard is not yet confirmed; "
                f"that renders as an open question instead of blocking)"
            )
        if has_transfers:
            for t_idx, transfer in enumerate(transfers):
                if not isinstance(transfer, dict):
                    errors.append(f"{where}: transfers[{t_idx}] must be a mapping")
                    continue
                if _empty(transfer.get("destination")):
                    errors.append(f"{where}: transfers[{t_idx}].destination is mandatory")
                # mechanism: one vocabulary string, or a list of them for
                # multi-jurisdiction safeguards (e.g. [sccs, uk-addendum]).
                mech = transfer.get("mechanism")
                mech_list = mech if isinstance(mech, list) else [mech]
                if not mech_list:
                    mech_list = [None]
                for m in mech_list:
                    if not (isinstance(m, str) and TRANSFER_MECHANISMS.match(m)):
                        errors.append(
                            f"{where}: transfers[{t_idx}].mechanism must match "
                            f"adequacy|dpf|sccs|bcrs|art49-DEROGATION|idta|uk-addendum|unknown "
                            f"— or a non-empty list of these for multi-jurisdiction "
                            f"safeguards (e.g. [sccs, uk-addendum])"
                        )
                    elif m.startswith("art49-"):
                        warnings.append(
                            f"{where}: transfers[{t_idx}] to {transfer.get('destination')!r} relies on "
                            f"an Art. 49 derogation ({m}). Per EDPB Guidelines 2/2018 derogations are "
                            f"interpreted restrictively and cover only occasional, non-repetitive "
                            f"transfers — a stable ongoing relationship needs an Art. 45/46 mechanism. "
                            f"Confirm occasionality or move to adequacy/SCCs/BCRs. "
                            f"(Counsel-side flag: not rendered into the record.)"
                        )
                # recipient: optional link to the recipients[] entry/entries this
                # transfer covers; renders inline so large registers stay readable.
                rcp = transfer.get("recipient")
                if rcp is not None and not (
                    (isinstance(rcp, str) and rcp.strip())
                    or (
                        isinstance(rcp, list)
                        and rcp
                        and all(isinstance(x, str) and x.strip() for x in rcp)
                    )
                ):
                    errors.append(
                        f"{where}: transfers[{t_idx}].recipient must be a non-empty "
                        f"string or list of strings naming the covered recipient(s)"
                    )

    _walk_gaps(reg, "register", gaps)
    return errors, contradictions, gaps, warnings, reg


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("register")
    ap.add_argument("--strict", action="store_true", help="open gaps also fail (exit 1)")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    args = ap.parse_args()

    errors, contradictions, gaps, warnings, _ = validate(args.register)

    if args.json:
        print(json.dumps(
            {"errors": errors, "contradictions": contradictions, "gaps": gaps,
             "warnings": warnings}, indent=2
        ))
    else:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        for c in contradictions:
            print(f"CONTRADICTION: {c}", file=sys.stderr)
        for g in gaps:
            print(f"GAP (open question): {g}", file=sys.stderr)
        for w in warnings:
            print(f"WARNING (counsel-side): {w}", file=sys.stderr)
        if not (errors or contradictions or gaps):
            print("register valid, no open gaps")
        elif not (errors or contradictions):
            print(f"register valid with {len(gaps)} open gap(s)")

    if errors:
        sys.exit(1)
    if contradictions:
        sys.exit(3)
    if gaps and args.strict:
        sys.exit(1)
    sys.exit(0)


if __name__ == "__main__":
    main()
