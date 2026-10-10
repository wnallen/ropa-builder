#!/usr/bin/env python3
"""export_ropa.py — DPV-aligned JSON-LD export of a register (ropaExport).

Usage:
    python3 export_ropa.py REGISTER.yaml --outdir DIR
            [--activity id[,id]] [--include-retired] [--strict]

Exports the register as one JSON-LD document using W3C DPV 2.1 concepts where
the mapping is MECHANICAL (roles, transfer-mechanism slugs, art9 flags,
jurisdiction codes, and any `concepts:` tags the register already carries —
validated against the vendored snapshot). Everything else exports as literal
text exactly as recorded: the export never guesses a DPV concept from free
text, mirroring the register's never-fabricate rule. Explicit `unknown`
values export verbatim and are additionally listed under openQuestions.

Exit codes (match build_ropa.py):
    0  written
    1  input / schema / completeness error (validator), or in-place refusal
    3  coherence contradiction (validator)
    2  written file fails to re-load as JSON (mirror of the OOXML gate)
"""

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_register import (  # noqa: E402
    CONCEPT_FIELDS,
    RegisterInputError,
    write_bytes_atomic,
    DPV_NAMESPACES,
    DPV_VERSION,
    normalize_dpv,
    resolve_recipient,
    covers_labels,
    validate,
    REGIMES,
    _is_unknown,
    entity_slug as make_entity_slug,
)

# Transfer-mechanism slug → DPV eu-gdpr transfer legal basis. Mechanical and
# closed: a slug not in this table exports as a literal only (idta and
# uk-addendum are UK instruments with no eu-gdpr concept; unknown is a gap).
# dpf maps to A45-3 because the EU–US Data Privacy Framework rests on an
# Art. 45(3) adequacy decision.
MECHANISM_DPV = {
    "adequacy": "eu-gdpr:A45-3",
    "dpf": "eu-gdpr:A45-3",
    "sccs": "eu-gdpr:A46-2-c",
    "bcrs": "eu-gdpr:A46-2-b",
    "art49-consent": "eu-gdpr:A49-1-a",
    "art49-contract": "eu-gdpr:A49-1-b",
    "art49-conclusion-of-contract": "eu-gdpr:A49-1-c",
    "art49-public-interest": "eu-gdpr:A49-1-d",
    "art49-legal-claims": "eu-gdpr:A49-1-e",
    "art49-vital-interests": "eu-gdpr:A49-1-f",
    "art49-public-register": "eu-gdpr:A49-1-g",
    "art49-legitimate-interests": "eu-gdpr:A49-2",
}

DISCLAIMER = (
    "AI-generated draft (ropa-builder) — not legal advice; not adopted until "
    "a human reviews and signs it."
)


def _ref(curie):
    return {"@id": curie}


def _listify(value):
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def _labels(value):
    """Free-text field → list of literal strings, exactly as recorded."""
    out = []
    for v in _listify(value):
        if isinstance(v, dict):
            # data_categories entries may be {name, special_category}
            name = v.get("name")
            if isinstance(name, str):
                out.append(name)
        elif v is not None:
            out.append(str(v))
    return out


def _tags(act, field, namespaces):
    """The register's own concepts: tags for a field, normalized to CURIEs.
    The register validated, so normalization cannot fail here."""
    tags = []
    for v in (act.get("concepts") or {}).get(field, []) or []:
        curie, err = normalize_dpv(v, namespaces)
        if curie:
            tags.append(_ref(curie))
    return tags


def _field(act, field, namespaces):
    """Literal values first (the record), concept tags after (annotations)."""
    return _labels(act.get(field)) + _tags(act, field, namespaces)


def _personal_data(act, namespaces):
    nodes = []
    for dc in _listify(act.get("data_categories")):
        if isinstance(dc, dict):
            node = {"rdfs:label": str(dc.get("name", ""))}
            sc = dc.get("special_category")
            if sc == "art9":
                node["@type"] = "dpv:SpecialCategoryPersonalData"
                node["specialCategory"] = "art9"
            elif sc == "art10":
                # No eu-gdpr concept models Art. 10 data as a class in the
                # vendored modules — the flag exports as a literal annotation.
                node["specialCategory"] = "art10"
            nodes.append(node)
        elif dc is not None:
            nodes.append({"rdfs:label": str(dc)})
    return nodes + _tags(act, "data_categories", namespaces)


def _transfers(act, vendors=None):
    # A recipient link written as a vendor slug exports as the same label the
    # recipient carries under dpv:hasRecipient, so `covers` joins the two.
    slug_labels = covers_labels(act, vendors, with_note=True)
    transfers = act.get("transfers")
    if not isinstance(transfers, list):
        return None if transfers in (None, "none") else str(transfers)
    out = []
    for t in transfers:
        if not isinstance(t, dict):
            continue
        node = {"destination": str(t.get("destination", ""))}
        mechs = [m for m in _listify(t.get("mechanism")) if isinstance(m, str)]
        if mechs:
            node["mechanism"] = mechs
            bases = [_ref(MECHANISM_DPV[m]) for m in mechs if m in MECHANISM_DPV]
            if bases:
                node["dpv:hasLegalBasis"] = bases
        if t.get("recipient") is not None:
            node["covers"] = [
                slug_labels.get(r, r) if isinstance(r, str) else r
                for r in _listify(t.get("recipient"))
            ]
        if t.get("docs") is not None:
            node["docs"] = str(t.get("docs"))
        out.append(node)
    return out


def _recipients(act, vendors):
    out = []
    for r in _listify(act.get("recipients")):
        resolved = resolve_recipient(r, vendors)
        if isinstance(resolved, dict):
            node = {"rdfs:label": str(resolved.get("name", ""))}
            tc = resolved.get("third_country")
            if tc is True or tc is False:
                node["thirdCountry"] = tc
            elif _is_unknown(tc):
                node["thirdCountry"] = "unknown"
            out.append(node)
        elif resolved is not None:
            out.append({"rdfs:label": str(resolved)})
    return out


def _entity_node(entity, roles):
    types = []
    if any(r in ("controller", "joint") for r in roles):
        types.append("dpv:DataController")
    if "processor" in roles:
        types.append("dpv:DataProcessor")
    node = {
        "@id": "#entity",
        "@type": types or ["dpv:Entity"],
        "dpv:hasName": str(entity.get("name", "")),
        "dpv:hasContact": entity.get("contact")
        if isinstance(entity.get("contact"), str) else json_safe(entity.get("contact")),
    }
    for key, label in (("dpo", "dataProtectionOfficer"),
                       ("representative", "representative")):
        val = entity.get(key)
        node[label] = val if isinstance(val, str) else json_safe(val)
    return node


def _safe_key(key):
    """A register mapping key as a plain JSON-LD term. A key starting with
    "@" is a JSON-LD keyword (an "@id" or "@type" inside retention rewrote the
    entity node) and a key with ":" is a compact IRI that could assert a DPV
    property; neutralise both so register data stays literal data."""
    key = str(key)
    if key.startswith("@"):
        key = "_" + key[1:]
    return key.replace(":", "_")


def json_safe(obj):
    """Register values are data: pass mappings/lists through (they came from
    the hardened YAML loader) with keys neutralised by _safe_key, stringify
    anything exotic."""
    if isinstance(obj, dict):
        return {_safe_key(k): json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [json_safe(v) for v in obj]
    if obj is None or isinstance(obj, (str, int, float, bool)):
        return obj
    return str(obj)


def activity_node(act, vendors, namespaces):
    role = act.get("role")
    node = {
        "@id": f"#{act.get('id')}",
        "@type": "dpv:Process",
        "rdfs:label": str(act.get("name", "")),
        "role": role,
        "status": act.get("status"),
    }
    if role in ("controller", "joint"):
        node["dpv:hasDataController"] = [_ref("#entity")]
        if role == "joint":
            node["jointControllers"] = json_safe(act.get("joint_controllers"))
        node["dpv:hasPurpose"] = _field(act, "purposes", namespaces)
        node["dpv:hasDataSubject"] = _field(act, "data_subjects", namespaces)
        node["dpv:hasPersonalData"] = _personal_data(act, namespaces)
        ret = act.get("retention")
        if isinstance(ret, dict):
            node["retention"] = json_safe(ret)
        elif ret is not None:
            node["retention"] = json_safe(ret)
        for f, key in (("lawful_basis", "dpv:hasLegalBasis"),
                       ("special_category_basis", "specialCategoryBasis"),
                       ("data_source", "dataSource")):
            if act.get(f) is not None or _tags(act, f, namespaces):
                vals = _field(act, f, namespaces) if f in CONCEPT_FIELDS \
                    else _labels(act.get(f))
                if vals:
                    node[key] = vals
    else:
        node["dpv:hasDataProcessor"] = [_ref("#entity")]
        node["controllers"] = _labels(act.get("controllers"))
        node["dpv:hasProcessing"] = _field(act, "processing_categories", namespaces)
    node["dpv:hasRecipient"] = _recipients(act, vendors)
    transfers = _transfers(act, vendors)
    if transfers is not None:
        node["transfers"] = transfers
    node["dpv:hasTechnicalOrganisationalMeasure"] = _field(act, "toms", namespaces)
    dpia = act.get("dpia_ref")
    if isinstance(dpia, dict):
        # Existence-only, like the rendered record: file + date, never the
        # screen conclusion, residual ratings or Art. 36 status.
        cite = {k: json_safe(dpia.get(k)) for k in ("file", "date") if dpia.get(k)}
        if cite:
            node["dpiaRef"] = cite
    return node


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("register")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--activity",
                    help="comma-separated activity id(s) — export only these")
    ap.add_argument("--include-retired", action="store_true",
                    help="export retired activities too (default: current processing only)")
    ap.add_argument("--strict", action="store_true",
                    help="refuse to export while open gaps (unknown values) remain")
    args = ap.parse_args()

    errors, contradictions, gaps, warnings, reg = validate(args.register)
    for e in errors:
        print(f"ERROR: {e}", file=sys.stderr)
    for c in contradictions:
        print(f"CONTRADICTION: {c}", file=sys.stderr)
    if errors:
        sys.exit(1)
    if contradictions:
        sys.exit(3)
    for w in warnings:
        print(f"WARNING (counsel-side): {w}", file=sys.stderr)
    if args.strict and gaps:
        for g in gaps:
            print(f"GAP (open question): {g}", file=sys.stderr)
        print("ERROR: --strict export refused while open gaps remain", file=sys.stderr)
        sys.exit(1)

    # The validator has already checked any concepts: tags against the
    # snapshot; the export only needs the namespace block to expand CURIEs,
    # so it uses the pinned constants instead of parsing the 110 KB file.
    namespaces = DPV_NAMESPACES

    acts = reg["activities"]
    if args.activity:
        wanted = [x.strip() for x in args.activity.split(",") if x.strip()]
        known = {a.get("id") for a in acts}
        missing = [x for x in wanted if x not in known]
        if missing:
            print(f"ERROR: --activity id(s) not in register: {', '.join(missing)}",
                  file=sys.stderr)
            sys.exit(1)
        acts = [a for a in acts if a.get("id") in wanted]
        print(f"note: partial export — {len(acts)} of {len(known)} activities "
              f"({', '.join(wanted)})")
    if not args.include_retired:
        retired = [a.get("id") for a in acts if a.get("status") == "retired"]
        acts = [a for a in acts if a.get("status") != "retired"]
        if retired:
            print(f"note: {len(retired)} retired activit{'y' if len(retired)==1 else 'ies'} "
                  f"kept in register, excluded from export: {', '.join(map(str, retired))}")
    if not acts:
        print("ERROR: no activities to export", file=sys.stderr)
        sys.exit(1)

    vendors = reg.get("vendors") or {}
    roles = {a.get("role") for a in acts}
    act_ids = {a.get("id") for a in acts}
    # Gaps for exported activities plus entity/vendor-level gaps (same scoping
    # idea as the rendered record's Open Questions section).
    act_gap = re.compile(r"^register\.activities\[(\d+)\]")
    open_qs = []
    for g in gaps:
        m = act_gap.match(g)
        if m:
            if reg["activities"][int(m.group(1))].get("id") in act_ids:
                open_qs.append(g)
        else:
            open_qs.append(g)

    doc = {
        "@context": {
            "dpv": namespaces["dpv"],
            "pd": namespaces["pd"],
            "eu-gdpr": namespaces["eu-gdpr"],
            "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
            "dct": "http://purl.org/dc/terms/",
            # Register-native keys (role, status, retention, transfers, …)
            # resolve under an experimental namespace — they carry the parts
            # of an Art. 30 record DPV does not model as properties.
            "@vocab": "urn:x-ropa-builder:v1#",
        },
        "@type": "dpv:ROPA",
        "dct:title": f"Record of processing activities — {reg['entity'].get('name')}",
        "dct:conformsTo": "GDPR Article 30 / UK GDPR Article 30",
        "dct:date": datetime.date.today().isoformat(),
        "dpvVersion": DPV_VERSION,
        "disclaimer": DISCLAIMER,
        "jurisdictions": [
            {"code": c, "label": REGIMES.get(c, {}).get("label", c)}
            for c in reg.get("jurisdictions", ["eu-gdpr"])
        ],
        "entity": _entity_node(reg.get("entity", {}), roles),
        "dpv:hasProcess": [activity_node(a, vendors, namespaces) for a in acts],
        "openQuestions": open_qs,
    }

    outdir = Path(args.outdir)
    try:
        outdir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"ERROR: cannot use --outdir {outdir}: {exc}", file=sys.stderr)
        sys.exit(1)
    entity_slug = make_entity_slug(reg["entity"]["name"])
    # Not resolved: resolve() would dereference a symlink planted at the
    # predictable name and the write would land on its target.
    path = outdir / f"RoPA_{entity_slug}_{datetime.date.today().isoformat()}.jsonld"
    if Path(args.register).resolve() == path.resolve():
        print("ERROR: refusing to overwrite the register itself", file=sys.stderr)
        sys.exit(1)
    if path.exists():
        print(f"note: overwriting existing {path.name}")
    # allow_nan=False: a YAML .nan/.inf would otherwise serialise as the
    # non-JSON token NaN, which json.loads accepts, so the re-load gate below
    # would not catch it.
    try:
        payload = json.dumps(doc, indent=2, ensure_ascii=False, allow_nan=False)
    except ValueError as exc:
        print(f"ERROR: register holds a value JSON cannot carry ({exc}) — "
              f"quote NaN/Infinity-like scalars", file=sys.stderr)
        sys.exit(1)
    # Atomic, never through a symlink planted at the predictable name.
    try:
        write_bytes_atomic(path, (payload + "\n").encode("utf-8"))
    except RegisterInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    # Mirror of the OOXML/reopen gate: the written export must re-load.
    try:
        json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"ERROR: written export does not re-load as JSON: {exc}",
              file=sys.stderr)
        sys.exit(2)
    print(f"wrote {path} ({len(acts)} activities) — JSON re-load check passed")


if __name__ == "__main__":
    main()
