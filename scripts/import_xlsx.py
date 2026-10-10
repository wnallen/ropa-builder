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
import datetime
import io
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
    write_bytes_atomic, resolve_recipient, _is_unknown,
)

MAX_SHEET_BYTES = MAX_REGISTER_BYTES  # same 5 MB pre-parse cap, same reason
MAX_SHEET_UNPACKED_BYTES = 50 * 1024 * 1024  # zip-bomb guard: decompressed size
# The unpacked-size guard does not bound what openpyxl materialises: in
# read_only mode it pads every row to the sheet's declared width and fills in
# missing rows, so one cell at XFD1048576 in a 5 KB file asks for ~10^10 cells.
# Read a bounded width, stream rows, and stop after a long empty run.
MAX_SHEET_COLS = 256
MAX_SHEET_ROWS = 20000
MAX_EMPTY_RUN = 1000
# The trailing line build_ropa.py writes under every rendered sheet.
RENDERED_MARK = "AI-generated draft (ropa-builder)"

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
    "activity id": "id",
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
    text = str(h or "").strip().lower()
    # Headers copied from a rendered record carry an article pinpoint or a
    # "(voluntary)" label: "Purposes of processing — Art. 30(1)(b)".
    text = re.sub(r"\s*[\u2014\u2013-]\s*art\.?\s*30\b.*\Z", "", text)
    text = text.replace("(voluntary)", "")
    slug = re.sub(r"[^a-z0-9]+", "_", text).strip("_")
    if slug in COLUMNS:
        return slug
    human = re.sub(r"[^a-z0-9]+", " ", text).strip()
    return HEADER_ALIASES.get(human)


def _split(cell):
    if cell is None:
        return []
    parts = re.split(r"[;\n]+", str(cell))
    return [p.strip() for p in parts if p.strip()]


def _stream_rows(row_iter, where):
    """Collect rows from an iterator, bounded: blank rows are skipped, a run of
    MAX_EMPTY_RUN blank rows ends the sheet, more than MAX_SHEET_ROWS rows is
    refused. Returns the list of rows (header first)."""
    rows, empty_run = [], 0
    for row in row_iter:
        if not any(str(c if c is not None else "").strip() for c in row):
            empty_run += 1
            if empty_run >= MAX_EMPTY_RUN and rows:
                print(f"import_xlsx: note: {where}: stopped reading after "
                      f"{MAX_EMPTY_RUN} consecutive blank rows (row "
                      f"{len(rows) + empty_run}) — rows further down are not "
                      f"imported", file=sys.stderr)
                break
            continue
        # Blank rows between data rows are kept (as empty lists) so the row
        # numbers in error messages still match the sheet; leading blanks
        # before the header are dropped.
        if rows:
            rows.extend([] for _ in range(empty_run))
        empty_run = 0
        rows.append(list(row))
        if len(rows) > MAX_SHEET_ROWS:
            _fail(1, f"{where}: more than {MAX_SHEET_ROWS} rows — refusing to "
                     f"parse; a register sheet is never this large")
    return rows


def _has_columns(headers, *fields):
    mapped = {_norm_header(h) for h in headers}
    return all(f in mapped for f in fields)


def read_rows(path, sheet_name):
    """Return a list of (sheet_label, headers, rows) from a .csv or .xlsx file.
    Without --sheet, a workbook contributes every sheet that has both an id and
    a role column (a cover or lookup sheet is skipped)."""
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
        return [(Path(path).name, reader[0], reader[1:])]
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
    if sheet_name and sheet_name not in wb.sheetnames:
        _fail(1, f"no sheet {sheet_name!r} (have: {', '.join(wb.sheetnames)})")
    out = []
    for name in ([sheet_name] if sheet_name else wb.sheetnames):
        ws = wb[name]
        try:
            # read_only parses the sheet lazily, so a malformed sheet XML
            # surfaces here, not at load_workbook.
            rows = _stream_rows(
                ws.iter_rows(max_col=MAX_SHEET_COLS, values_only=True),
                f"sheet {name!r}")
        except SystemExit:
            raise
        except Exception as exc:  # noqa: BLE001 — same contract as above
            _fail(1, f"cannot read worksheet {name!r}: {type(exc).__name__}: {exc}")
        if any(isinstance(c, str) and c.startswith(RENDERED_MARK)
               for r in rows for c in r):
            _fail(1, f"sheet {name!r} is a record rendered by build_ropa.py, not "
                     f"an import sheet — its cells hold rendered text (instrument "
                     f"names, [third country] markers) that does not map back to "
                     f"the register. The register YAML it was rendered from is "
                     f"the source of truth; to migrate a spreadsheet, start from "
                     f"--template")
        if not rows:
            if sheet_name:
                _fail(1, "sheet is empty")
            continue
        if sheet_name or _has_columns(rows[0], "id", "role"):
            out.append((name, rows[0], rows[1:]))
    if not out:
        _fail(1, f"no sheet has both an 'id' and a 'role' column (sheets: "
                 f"{', '.join(wb.sheetnames)}) — name one with --sheet, or "
                 f"generate the canonical layout with --template")
    return out


def _cell_date(value):
    """A review-date cell as YYYY-MM-DD, or None if it is not exactly a date.
    A spreadsheet date arrives as a datetime; a text cell must be a plain ISO
    date (a midnight time suffix from a CSV export is tolerated). Anything
    else — "2026-01-15 (draft, not reviewed)" — is refused, never truncated."""
    if isinstance(value, datetime.datetime):
        if value.time() != datetime.time(0, 0):
            return None
        return value.date().isoformat()
    if isinstance(value, datetime.date):
        return value.isoformat()
    text = str(value).strip()
    m = re.match(r"^(\d{4}-\d{2}-\d{2})(?:[ T]00:00(?::00)?)?\Z", text)
    if m and is_iso_date(m.group(1)):
        return m.group(1)
    return None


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
        if not get(field):
            continue
        val = _cell_date(cells[colmap[field]])
        if val is None:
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


def _recipient_index(existing, vendors):
    """name -> register entry, for every recipient the register names: a
    plain string, a {name, ...} entry, or a {vendor: slug} reference under
    its registry name (with and without its note)."""
    index = {}
    for r in existing:
        if isinstance(r, str):
            index.setdefault(r, r)
        elif isinstance(r, dict) and isinstance(r.get("name"), str):
            index.setdefault(r["name"], r)
        elif isinstance(r, dict) and isinstance(r.get("vendor"), str):
            entry = (vendors or {}).get(r["vendor"])
            if isinstance(entry, dict) and isinstance(entry.get("name"), str):
                index.setdefault(entry["name"], r)
            resolved = resolve_recipient(r, vendors)
            if isinstance(resolved, dict) and isinstance(resolved.get("name"), str):
                index.setdefault(resolved["name"], r)
    return index


def _reconcile_recipients(existing, sheet, third_stated, vendors=None):
    """Return the sheet's recipients list with the register's per-recipient
    facts carried over where the sheet did not state them.

    A recipients cell states names. Only a third_country_recipients cell states
    third-country status; when it is empty the sheet is silent on the flag, so
    a matching register entry keeps its own third_country (and any docs or
    note) instead of being compared against a manufactured 'unknown'. A
    {vendor: slug} reference is matched by its registry name and always kept
    as the reference: the registry is authoritative for the vendor's name and
    third-country status, so the sheet never replaces it with a plain entry."""
    if not isinstance(existing, list) or not isinstance(sheet, list):
        return sheet
    index = _recipient_index(existing, vendors)
    out = []
    for r in sheet:
        prior = index.get(r.get("name"))
        if prior is None:
            out.append(r)
        elif isinstance(prior, dict) and "vendor" in prior:
            out.append(prior)
        elif isinstance(prior, str):
            out.append(r if third_stated and r.get("third_country") is True else prior)
        else:
            merged = dict(prior)
            if third_stated:
                merged["third_country"] = r.get("third_country", "unknown")
            out.append(merged)
    return out


def _merge_retention(existing, sheet):
    """Overlay only the retention keys the sheet states (limit and/or
    criteria) on the register's mapping."""
    if not isinstance(existing, dict) or not isinstance(sheet, dict):
        return sheet
    merged = dict(existing)
    merged.update(sheet)
    return merged


def _merge_transfers(existing, sheet):
    """The sheet states each transfer's destination and mechanism; the
    register's other keys on the same destination (docs, recipient link)
    carry over instead of being deleted."""
    if not isinstance(existing, list) or not isinstance(sheet, list):
        return sheet
    pool = [t for t in existing if isinstance(t, dict)]
    out = []
    for t in sheet:
        prior = next((p for p in pool if p.get("destination") == t["destination"]), None)
        if prior is None:
            out.append(t)
            continue
        pool.remove(prior)
        merged = dict(prior)
        merged.update(t)
        out.append(merged)
    return out


def _merge_categories(existing, sheet):
    """Data categories match by name; a sheet entry without a [art9]/[art10]
    suffix is silent on the flag, so the register's flag (and its form) is
    kept."""
    if not isinstance(existing, list) or not isinstance(sheet, list):
        return sheet
    index = {}
    for c in existing:
        name = c if isinstance(c, str) else (c.get("name") if isinstance(c, dict) else None)
        if isinstance(name, str):
            index.setdefault(name, c)
    out = []
    for c in sheet:
        prior = index.get(c["name"])
        if prior is None or "special_category" in c:
            if prior is not None and isinstance(prior, dict):
                merged = dict(prior)
                merged.update(c)
                out.append(merged)
            else:
                out.append(c)
        else:
            out.append(prior)
    return out


MERGERS = {"retention": _merge_retention, "transfers": _merge_transfers,
           "data_categories": _merge_categories}


def _write_template(tpath):
    """Write the header template — never over an existing file, never
    through a symlink."""
    suffix = tpath.suffix.lower()
    if suffix not in (".csv", ".xlsx"):
        _fail(1, f"--template path must end in .csv or .xlsx (got {tpath.name!r})")
    if tpath.exists() or tpath.is_symlink():
        _fail(1, f"--template {tpath} already exists — refusing to overwrite it")
    if suffix == ".csv":
        buf = io.StringIO(newline="")
        w = csv.writer(buf)
        w.writerow(COLUMNS)
        w.writerow([TEMPLATE_EXAMPLE.get(c, "") for c in COLUMNS])
        data = buf.getvalue().encode("utf-8")
    else:
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = "RoPA"
        ws.append(COLUMNS)
        ws.append([TEMPLATE_EXAMPLE.get(c, "") for c in COLUMNS])
        out = io.BytesIO()
        wb.save(out)
        data = out.getvalue()
    try:
        write_bytes_atomic(tpath, data)
    except RegisterInputError as exc:
        _fail(1, str(exc))


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sheet", nargs="?")
    ap.add_argument("--template", help="write the canonical header template "
                                       "(csv or xlsx by extension) and exit")
    ap.add_argument("--out", help="path for the resulting register YAML")
    ap.add_argument("--into", help="existing register to merge the sheet into")
    ap.add_argument("--sheet", dest="sheet_name",
                    help="worksheet name (default: every sheet with an id and a "
                         "role column)")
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
        _write_template(tpath)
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

    activities, seen = [], set()
    stated_by_id, third_by_id = {}, {}
    for sheet_label, headers, rows in read_rows(args.sheet, args.sheet_name):
        colmap, unmapped = {}, []
        for idx, h in enumerate(headers):
            field = _norm_header(h)
            if field in colmap:
                # Two headers for one field: whichever came last used to win
                # silently, dropping the other column's data.
                _fail(1, f"{sheet_label}: headers {headers[colmap[field]]!r} and "
                         f"{h!r} both map to {field} — keep one column")
            if field:
                colmap[field] = idx
            elif str(h or "").strip() and any(
                    idx < len(r) and str(r[idx] if r[idx] is not None else "").strip()
                    for r in rows):
                unmapped.append(str(h))
        if "id" not in colmap:
            _fail(1, f"{sheet_label}: no usable 'id' column found in headers "
                     f"{headers!r} — generate the canonical layout with --template")
        if unmapped:
            print(f"import_xlsx: WARNING: {sheet_label}: column(s) {unmapped} hold "
                  f"data but map to no register field — not imported; rename "
                  f"them to a --template header if they carry Art. 30 facts",
                  file=sys.stderr)
        for i, cells in enumerate(rows, 2):
            if not any(str(c if c is not None else "").strip() for c in cells):
                continue
            act, stated, third_stated = parse_row(list(cells), colmap, i)
            if act["id"] in seen:
                _fail(1, f"{sheet_label} row {i}: duplicate id {act['id']!r} in sheet")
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

    # String ids only: a malformed id (a list) is unhashable; validating the
    # merged result reports it.
    by_id = {a.get("id"): a for a in reg["activities"]
             if isinstance(a, dict) and isinstance(a.get("id"), str)}
    vendors = reg.get("vendors") if isinstance(reg.get("vendors"), dict) else {}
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
                existing.get("recipients"), act["recipients"],
                third_by_id[act["id"]], vendors)
        for field in list(act):
            if field not in stated:
                del act[field]
            elif field in MERGERS:
                # Field-by-field, like the top level: what the sheet does not
                # state inside retention / transfers / data categories is
                # silence, never a deletion.
                act[field] = MERGERS[field](existing.get(field), act[field])
        for field, value in act.items():
            if field in existing and existing[field] != value \
                    and not _is_unknown(existing[field]):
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
            if field not in existing or _is_unknown(existing[field]) \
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
