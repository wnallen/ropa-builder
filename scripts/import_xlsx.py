#!/usr/bin/env python3
"""import_xlsx.py — import a spreadsheet RoPA (xlsx/csv) into a register (ropa-builder).

Usage:
    python3 import_xlsx.py SHEET.xlsx|SHEET.csv --out NEW.yaml
                           [--into REGISTER.yaml] [--sheet NAME]
                           [--entity-name X --entity-contact X]
                           [--jurisdictions eu-gdpr,uk-gdpr]
                           [--prefer register|sheet] [--json]
    python3 import_xlsx.py --template TEMPLATE.csv|TEMPLATE.xlsx

Most organisations that already keep a RoPA keep it in a spreadsheet (the ICO
and CNIL templates are spreadsheets). This script maps one activity per row
into schema v1, tagged `provenance: imported:xlsx`, so an existing register
migrates in instead of being re-typed. It imports only what the sheet states:
missing mandatory fields become the explicit value 'unknown' (never invented),
and a cell that cannot be parsed into the schema's vocabulary is a clean
error, never a silent guess.

Column headers (case- and punctuation-insensitive; --template writes them):
    id, name, role, status, purposes, lawful_basis, data_subjects,
    data_categories, special_category_basis, recipients,
    third_country_recipients, transfers, retention_limit, retention_criteria,
    toms, controllers, processing_categories, joint_controllers, data_source,
    owner, last_reviewed, review_due
Multi-value cells split on ";" or newlines. data_categories entries suffixed
"[art9]" / "[art10]" carry the special-category flag. transfers cells hold
"Destination: mechanism" entries (mechanism list joins with "+"; omitted
mechanism = unknown). Recipients named in third_country_recipients get
third_country: true; all others get the explicit value 'unknown' — the sheet
being silent on third-country status is a gap, not a fact. role is mandatory
per row (it selects the Art. 30(1) vs 30(2) field set); a blank status
defaults to active for a new entry only.

Merging (--into): only the fields a row actually states are compared with
and written over the existing entry. Blank cells are the sheet's silence —
they never raise a conflict and never replace a register value, and an empty
third_country_recipients cell leaves the register's third-country flags as
they are.

Exit codes:
    0  imported (register written and re-validated; gaps allowed)
    1  input / schema error (unreadable sheet, unknown role, unparseable
       mechanism or date, --out equal to --into, merged result fails
       validation, oversized input)
    3  conflict (an existing entry disagrees with the sheet on a mapped value
       and no --prefer was given — nothing written)

Never mutates an existing register in place: --out must differ from --into.
"""

import argparse
import csv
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
    MAX_REGISTER_BYTES, ROLES, STATUSES, TRANSFER_MECHANISMS, ART49_DEROGATIONS,
    is_iso_date, RegisterInputError, load_capped_yaml, write_validated_register,
)

MAX_SHEET_BYTES = MAX_REGISTER_BYTES  # same 5 MB pre-parse cap, same reason
MAX_SHEET_UNPACKED_BYTES = 50 * 1024 * 1024  # zip-bomb guard: decompressed size

COLUMNS = [
    "id", "name", "role", "status", "purposes", "lawful_basis",
    "data_subjects", "data_categories", "special_category_basis",
    "recipients", "third_country_recipients", "transfers",
    "retention_limit", "retention_criteria", "toms", "controllers",
    "processing_categories", "joint_controllers", "data_source",
    "owner", "last_reviewed", "review_due",
]
# Human headers that map onto canonical columns (after normalization).
HEADER_ALIASES = {
    "activity id": "id", "activity": "id",
    "activity name": "name", "processing activity": "name",
    "purpose": "purposes", "purposes of processing": "purposes",
    "lawful basis": "lawful_basis", "legal basis": "lawful_basis",
    "categories of data subjects": "data_subjects",
    "categories of personal data": "data_categories",
    "special category basis": "special_category_basis",
    "categories of recipients": "recipients",
    "third country recipients": "third_country_recipients",
    "third country transfers": "transfers", "transfers and safeguards": "transfers",
    "retention": "retention_limit", "retention period": "retention_limit",
    "retention criteria": "retention_criteria",
    "security measures": "toms",
    "technical and organisational measures": "toms",
    "categories of processing": "processing_categories",
    "joint controllers": "joint_controllers",
    "source of the data": "data_source", "data source": "data_source",
    "last reviewed": "last_reviewed", "review due": "review_due",
}
LIST_FIELDS = {"purposes", "data_subjects", "recipients", "controllers",
               "processing_categories", "joint_controllers"}
# No leading `\s*`: searched at every offset of a long run of spaces it
# backtracked quadratically. The caller strips the remainder anyway.
SPECIAL_FLAG = re.compile(r"\[(art9|art10)\]\s*\Z", re.IGNORECASE)

TEMPLATE_EXAMPLE = {
    "id": "hr-payroll",
    "name": "Payroll administration",
    "role": "controller",
    "status": "active",
    "purposes": "Paying staff; Meeting tax and social-security obligations",
    "lawful_basis": "Art. 6(1)(b); Art. 6(1)(c)",
    "data_subjects": "Employees",
    "data_categories": "Identification data; Bank details; Salary data; "
                       "Trade-union deduction records [art9]",
    "special_category_basis": "Art. 9(2)(b) employment-law obligations",
    "recipients": "Payroll bureau; Tax authority",
    "third_country_recipients": "Payroll bureau",
    "transfers": "United States: sccs+uk-addendum",
    "retention_limit": "6 years after employment ends",
    "retention_criteria": "Tax-law record duties",
    "toms": "Per ISMS: access control, encryption at rest",
    "controllers": "",
    "processing_categories": "",
    "joint_controllers": "",
    "data_source": "Directly from employees; payroll bureau",
    "owner": "Head of HR",
    "last_reviewed": "2026-01-15",
    "review_due": "2027-01-15",
}


def _fail(code, msg):
    print(f"import_xlsx: {msg}", file=sys.stderr)
    sys.exit(code)


def _norm_header(h):
    slug = re.sub(r"[^a-z0-9]+", "_", str(h or "").strip().lower()).strip("_")
    if slug in COLUMNS:
        return slug
    human = re.sub(r"[^a-z0-9]+", " ", str(h or "").strip().lower()).strip()
    return HEADER_ALIASES.get(human)


def _split(cell):
    if cell is None:
        return []
    parts = re.split(r"[;\n]+", str(cell))
    return [p.strip() for p in parts if p.strip()]


def read_rows(path, sheet_name):
    """Return (headers, rows) from a .csv or .xlsx file."""
    if os.path.getsize(path) > MAX_SHEET_BYTES:
        _fail(1, f"sheet exceeds {MAX_SHEET_BYTES} bytes — refusing to parse")
    if str(path).lower().endswith(".csv"):
        try:
            with open(path, newline="", encoding="utf-8-sig") as fh:
                reader = list(csv.reader(fh))
        except UnicodeDecodeError as exc:
            _fail(1, f"csv is not UTF-8 ({exc}) — re-save the sheet as UTF-8 "
                     f"(Excel: 'CSV UTF-8'); never guess at an encoding")
        except csv.Error as exc:
            _fail(1, f"csv parse error: {exc}")
        if not reader:
            _fail(1, "sheet is empty")
        return reader[0], reader[1:]
    try:
        from openpyxl import load_workbook
    except ImportError:  # pragma: no cover
        _fail(1, "openpyxl is required for .xlsx input (pip install openpyxl)")
    # The 5 MB cap is on the compressed file; a workbook is a zip and one
    # cell of repeated text compresses a thousandfold. Bound what the parser
    # will actually materialise before handing the file to openpyxl.
    import zipfile
    try:
        with zipfile.ZipFile(path) as zf:
            unpacked = sum(i.file_size for i in zf.infolist())
    except (zipfile.BadZipFile, OSError) as exc:
        _fail(1, f"cannot read workbook: {exc}")
    if unpacked > MAX_SHEET_UNPACKED_BYTES:
        _fail(1, f"workbook unpacks to {unpacked} bytes (cap "
                 f"{MAX_SHEET_UNPACKED_BYTES}) — refusing to parse; a register "
                 f"sheet is never this large")
    try:
        wb = load_workbook(path, data_only=True, read_only=True)
    except Exception as exc:  # noqa: BLE001 — any parse failure is a clean input error
        _fail(1, f"cannot read workbook: {exc}")
    if sheet_name:
        if sheet_name not in wb.sheetnames:
            _fail(1, f"no sheet {sheet_name!r} (have: {', '.join(wb.sheetnames)})")
        ws = wb[sheet_name]
    else:
        ws = wb[wb.sheetnames[0]]
    try:
        # read_only parses the sheet lazily, so a malformed sheet XML
        # surfaces here, not at load_workbook.
        rows = [[c for c in row] for row in ws.iter_rows(values_only=True)]
    except Exception as exc:  # noqa: BLE001 — same contract as above
        _fail(1, f"cannot read worksheet: {exc}")
    if not rows:
        _fail(1, "sheet is empty")
    return list(rows[0]), rows[1:]


def parse_row(cells, colmap, row_no):
    """Map one sheet row to a schema-v1 activity. Explicit unknowns, no guesses."""
    def get(field):
        idx = colmap.get(field)
        if idx is None or idx >= len(cells) or cells[idx] is None:
            return ""
        return str(cells[idx]).strip()

    aid = get("id")
    if not aid:
        _fail(1, f"row {row_no}: id is mandatory")
    # Role selects the Art. 30(1) vs 30(2) field set — a legal fact the sheet
    # must state, never a default this script invents.
    role = get("role").lower()
    if not role:
        _fail(1, f"row {row_no}: role is mandatory (one of {sorted(ROLES)}) — "
                 f"the sheet must state it; never guess")
    if role not in ROLES:
        _fail(1, f"row {row_no}: role must be one of {sorted(ROLES)} (got {role!r})")
    status = get("status").lower() or "active"
    if status not in STATUSES:
        _fail(1, f"row {row_no}: status must be one of {sorted(STATUSES)} (got {status!r})")

    act = {"id": aid, "name": get("name") or "unknown", "role": role,
           "status": status, "provenance": "imported:xlsx"}
    # Fields the sheet actually states. Everything else this function writes
    # (the explicit 'unknown's below, the default status) is the sheet's
    # silence made visible — never a fact to merge over a register value.
    stated = {"id", "role"}
    if get("name"):
        stated.add("name")
    if get("status"):
        stated.add("status")
    third_stated = bool(get("third_country_recipients"))

    for field in LIST_FIELDS:
        values = _split(get(field))
        if field == "recipients":
            continue  # handled below with third-country flags
        if values:
            act[field] = values

    cats = []
    for raw in _split(get("data_categories")):
        m = SPECIAL_FLAG.search(raw)
        if m:
            cats.append({"name": SPECIAL_FLAG.sub("", raw).strip(),
                         "special_category": m.group(1).lower()})
        else:
            cats.append({"name": raw})
    if cats:
        act["data_categories"] = cats

    third = set(_split(get("third_country_recipients")))
    recips = []
    for name in _split(get("recipients")):
        recips.append({"name": name,
                       "third_country": True if name in third else "unknown"})
    unmatched = third - {r["name"] for r in recips}
    if unmatched:
        _fail(1, f"row {row_no}: third_country_recipients "
                 f"{sorted(unmatched)} do not appear in recipients")
    if recips:
        act["recipients"] = recips

    transfers = []
    for raw in _split(get("transfers")):
        if raw.lower() == "none":
            continue
        dest, _, mech = raw.partition(":")
        dest, mech = dest.strip(), mech.strip()
        if not dest:
            _fail(1, f"row {row_no}: transfer entry {raw!r} has no destination")
        mechs = [m.strip() for m in mech.split("+") if m.strip()] or ["unknown"]
        for m in mechs:
            if not TRANSFER_MECHANISMS.match(m):
                _fail(1, f"row {row_no}: transfer mechanism {m!r} is not in the "
                         f"vocabulary (adequacy|dpf|sccs|bcrs|art49-DEROGATION|"
                         f"idta|uk-addendum|unknown; DEROGATION one of "
                         f"{', '.join(ART49_DEROGATIONS)}) — fix the cell, never guess")
        transfers.append({"destination": dest,
                          "mechanism": mechs[0] if len(mechs) == 1 else mechs})
    if transfers:
        act["transfers"] = transfers

    limit, criteria = get("retention_limit"), get("retention_criteria")
    if limit or criteria:
        act["retention"] = {}
        if limit:
            act["retention"]["limit"] = limit
        if criteria:
            act["retention"]["criteria"] = criteria

    for field in ("lawful_basis", "special_category_basis", "toms",
                  "data_source", "owner"):
        if get(field):
            act[field] = get(field)
    for field in ("last_reviewed", "review_due"):
        val = get(field)
        if not val:
            continue
        val = val.split("T")[0].split(" ")[0]  # openpyxl may hand back datetimes
        if not is_iso_date(val):
            _fail(1, f"row {row_no}: {field} must be a real ISO date YYYY-MM-DD "
                     f"(got {get(field)!r})")
        act[field] = val

    stated.update(k for k in act if k not in ("provenance", "status", "name"))

    # Mandatory Art. 30 fields the sheet left blank become explicit unknowns —
    # the sheet's silence is a gap to surface, never a value to invent.
    mandatory = (["purposes", "data_subjects", "data_categories", "recipients",
                  "retention", "toms"] if role in ("controller", "joint")
                 else ["controllers", "processing_categories", "toms"])
    if role == "joint":
        mandatory.append("joint_controllers")
    for field in mandatory:
        act.setdefault(field, "unknown")
    return act, stated, third_stated


def _reconcile_recipients(existing, sheet, third_stated):
    """Return the sheet's recipients list with the register's per-recipient
    facts carried over where the sheet did not state them.

    A recipients cell states names. Only a third_country_recipients cell states
    third-country status; when it is empty the sheet is silent on the flag, so
    a matching register entry keeps its own third_country (and any vendor
    reference, docs or note) instead of being compared against a manufactured
    'unknown'."""
    if not isinstance(existing, list) or not isinstance(sheet, list):
        return sheet
    by_name = {r.get("name"): r for r in existing
               if isinstance(r, dict) and isinstance(r.get("name"), str)}
    out = []
    for r in sheet:
        prior = by_name.get(r.get("name"))
        if prior is None:
            out.append(r)
            continue
        merged = dict(prior)
        if third_stated:
            merged["third_country"] = r.get("third_country", "unknown")
        out.append(merged)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sheet", nargs="?")
    ap.add_argument("--template", help="write the canonical header template "
                                       "(csv or xlsx by extension) and exit")
    ap.add_argument("--out", help="path for the resulting register YAML")
    ap.add_argument("--into", help="existing register to merge the sheet into")
    ap.add_argument("--sheet", dest="sheet_name",
                    help="worksheet name (default: first sheet)")
    ap.add_argument("--entity-name")
    ap.add_argument("--entity-contact")
    ap.add_argument("--jurisdictions", default="eu-gdpr",
                    help="comma-separated regime codes (default eu-gdpr)")
    ap.add_argument("--prefer", choices=["register", "sheet"],
                    help="resolve merge conflicts in the stated direction "
                         "(default: stop with exit 3 and show the diff)")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    args = ap.parse_args()

    if args.template:
        tpath = Path(args.template)
        if tpath.suffix.lower() == ".csv":
            with open(tpath, "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                w.writerow(COLUMNS)
                w.writerow([TEMPLATE_EXAMPLE.get(c, "") for c in COLUMNS])
        else:
            from openpyxl import Workbook
            wb = Workbook()
            ws = wb.active
            ws.title = "RoPA"
            ws.append(COLUMNS)
            ws.append([TEMPLATE_EXAMPLE.get(c, "") for c in COLUMNS])
            wb.save(tpath)
        print(f"wrote template {tpath} — one activity per row; delete the "
              f"example row before importing")
        sys.exit(0)

    if not args.sheet or not args.out:
        _fail(1, "SHEET and --out are required (or --template)")
    out_path = Path(args.out)
    if args.into and out_path.resolve() == Path(args.into).resolve():
        _fail(1, "--out must differ from --into — never mutate the user's "
                 "register in place (write a new copy)")
    if out_path.resolve() == Path(args.sheet).resolve():
        _fail(1, "--out must differ from SHEET — the import must not overwrite "
                 "its own input")
    if not os.path.exists(args.sheet):
        _fail(1, f"file not found: {args.sheet}")

    headers, rows = read_rows(args.sheet, args.sheet_name)
    colmap = {}
    for idx, h in enumerate(headers):
        field = _norm_header(h)
        if field:
            colmap[field] = idx
    if "id" not in colmap:
        _fail(1, f"no usable 'id' column found in headers {headers!r} — "
                 f"generate the canonical layout with --template")

    activities, seen = [], set()
    stated_by_id, third_by_id = {}, {}
    for i, cells in enumerate(rows, 2):
        if not any(str(c or "").strip() for c in cells):
            continue
        act, stated, third_stated = parse_row(list(cells), colmap, i)
        if act["id"] in seen:
            _fail(1, f"row {i}: duplicate id {act['id']!r} in sheet")
        seen.add(act["id"])
        stated_by_id[act["id"]] = stated
        third_by_id[act["id"]] = third_stated
        activities.append(act)
    if not activities:
        _fail(1, "sheet has no activity rows")

    report = {"imported": [], "merged": [], "conflicts": [], "resolutions": []}
    if args.into:
        try:
            reg = load_capped_yaml(args.into, "register")
        except RegisterInputError as exc:
            _fail(1, str(exc))
        if not isinstance(reg, dict) or not isinstance(reg.get("activities"), list):
            _fail(1, "--into register must be a mapping with an activities list")
    else:
        reg = {
            "schema_version": 1,
            "jurisdictions": [c.strip() for c in args.jurisdictions.split(",") if c.strip()],
            "entity": {
                "name": args.entity_name or "unknown",
                "contact": args.entity_contact or "unknown",
                "representative": "unknown",
                "dpo": "unknown",
            },
            "activities": [],
        }

    by_id = {a.get("id"): a for a in reg["activities"] if isinstance(a, dict)}
    conflicts = []
    for act in activities:
        existing = by_id.get(act["id"])
        if existing is None:
            reg["activities"].append(act)
            report["imported"].append(act["id"])
            continue
        # Merge gate: a sheet value that disagrees with the register stops the
        # run — never silently overwrite either source. Only fields the sheet
        # actually states take part: a blank cell is silence, and the explicit
        # 'unknown' parse_row wrote for it is never a sheet fact to compare or
        # to write over a register value (a stray 'unknown' on recipients
        # would disarm the third-country → transfer gate).
        stated = stated_by_id[act["id"]]
        if "recipients" in stated:
            act["recipients"] = _reconcile_recipients(
                existing.get("recipients"), act["recipients"], third_by_id[act["id"]])
        for field in list(act):
            if field not in stated:
                del act[field]
        for field, value in act.items():
            if field in existing and existing[field] != value \
                    and existing[field] != "unknown":
                conflicts.append({"activity": act["id"], "field": field,
                                  "register": existing[field], "sheet": value})
        report["merged"].append(act["id"])
    if conflicts and not args.prefer:
        report["conflicts"] = conflicts
        if args.json:
            print(json.dumps(report, indent=2, default=str))
        for c in conflicts:
            print(f"CONFLICT: {c['activity']}.{c['field']}: register has "
                  f"{c['register']!r}, sheet has {c['sheet']!r}", file=sys.stderr)
        print("import_xlsx: merge-conflict gate — ask which value governs, then "
              "re-run with --prefer register|sheet (nothing was written)",
              file=sys.stderr)
        sys.exit(3)
    for act in activities:
        existing = by_id.get(act["id"])
        if existing is None:
            continue
        for field, value in act.items():
            if field not in existing or existing[field] == "unknown" \
                    or args.prefer == "sheet":
                if existing.get(field) != value:
                    existing[field] = value
                    fp = existing.get("field_provenance")
                    fp = dict(fp) if isinstance(fp, dict) else {}
                    fp[field] = "imported:xlsx"
                    existing["field_provenance"] = fp
    for c in conflicts:
        report["resolutions"].append({**c, "kept": args.prefer})

    # Validate before the register lands at --out: an import that breaks the
    # register is an error, not a delivery, and must leave no file behind.
    try:
        errors, contradictions, gaps, warnings, written = \
            write_validated_register(out_path, reg)
    except RegisterInputError as exc:
        _fail(1, str(exc))
    report["validation"] = {"errors": errors, "contradictions": contradictions,
                            "gaps": len(gaps), "warnings": warnings}
    if written:
        report["wrote"] = str(out_path)
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    if errors or contradictions:
        for e in errors:
            print(f"ERROR: imported register failed validation: {e}", file=sys.stderr)
        for c in contradictions:
            print(f"CONTRADICTION: imported register: {c}", file=sys.stderr)
        print("import_xlsx: nothing was written", file=sys.stderr)
        sys.exit(1 if errors else 3)
    if not args.json:
        print(f"imported {len(report['imported'])} new and merged "
              f"{len(report['merged'])} existing activit"
              f"{'y' if len(activities) == 1 else 'ies'} -> {out_path}")
        for r in report["resolutions"]:
            print(f"resolved: {r['activity']}.{r['field']} kept {r['kept']} value")
        for w in warnings:
            print(f"WARNING (counsel-side): {w}", file=sys.stderr)
        print(f"open gaps: {len(gaps)} (explicit unknowns — the sheet's "
              f"silence, surfaced)")
    sys.exit(0)


if __name__ == "__main__":
    main()
