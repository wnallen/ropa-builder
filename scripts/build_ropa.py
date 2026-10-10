#!/usr/bin/env python3
"""build_ropa.py — render producible Art. 30 records from a per-entity register.

Usage:
    python3 build_ropa.py REGISTER.yaml --outdir DIR [--role controller|processor|all]
                                        [--validator PATH] [--no-validate]

Renders one .docx per role present in the register (controller record covers
controller + joint entries; processor record covers processor entries).
Never renders an invalid register: runs validate_register first and refuses on
errors (exit 1) or contradictions (exit 3). Open gaps render as flagged open
questions. After writing, each file is checked with the public docx OOXML
validator; a validator rejection exits 2 (a validator that cannot run skips
with a warning).

Posture: producible-by-design (Art. 30(4)) — no privilege banner. Every output
self-identifies as an AI-generated draft for DPO review.
"""

import argparse
import datetime
import io
import re
import subprocess
import sys
from pathlib import Path

import yaml
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_register import (  # noqa: E402
    validate, _is_unknown, REGIMES, resolve_recipient, covers_labels,
    write_bytes_atomic, RegisterInputError, entity_slug as make_entity_slug,
)

DRAFT_NOTICE = "AI-generated draft (ropa-builder) — for DPO review; not legal advice"
DEFAULT_VALIDATOR = Path("/mnt/skills/public/docx/scripts/office/validate.py")

# The register YAML keeps the slug vocabulary; the producible record — read by
# a supervisory authority — gets the instrument's name.
MECHANISM_LABELS = {
    "adequacy": "Adequacy decision (Art. 45)",
    "dpf": "EU–US Data Privacy Framework (Art. 45 adequacy)",
    "sccs": "Standard Contractual Clauses (Art. 46(2)(c))",
    "bcrs": "Binding Corporate Rules (Art. 46(2)(b))",
    "idta": "UK International Data Transfer Agreement (IDTA)",
    "uk-addendum": "UK Addendum to the EU SCCs",
}


def _mechanism_label(mech):
    if isinstance(mech, list):
        return " + ".join(_mechanism_label(m) for m in mech)
    if not isinstance(mech, str):
        return _fmt(mech)
    if _is_unknown(mech):
        return "mechanism unknown — open question"
    if mech.startswith("art49-"):
        return f"Art. 49 derogation ({mech[len('art49-'):]})"
    return MECHANISM_LABELS.get(mech, mech)


def _fmt(value, prov_tag=None):
    """Render a register value as record text, flagging unknowns and assumptions."""
    if value is None:
        return ""
    if _is_unknown(value):
        return "Unknown — open question"
    if isinstance(value, list):
        return "; ".join(filter(None, (_fmt(v) for v in value)))
    if isinstance(value, dict):
        if "name" in value:  # recipient / data-category / person style
            text = str(value["name"])
            for extra in ("email", "contact"):
                if not _empty_str(value.get(extra)):
                    text += f" — {value[extra]}"
            if value.get("special_category") in ("art9", "art10"):
                text += f" [{value['special_category'].replace('art', 'Art. ')} data]"
            if value.get("third_country") is True:
                text += " [third country]"
            return text
        return "; ".join(f"{k}: {_fmt(v)}" for k, v in value.items() if not _empty_str(v))
    if value == "not_required":
        return "Not required"
    if value == "none":
        return "None designated"
    text = str(value)
    if prov_tag and prov_tag != "stated":
        text += f" [{prov_tag}]"
    return text


def _empty_str(v):
    return v is None or (isinstance(v, str) and not v.strip())


def _retention(ret):
    if _is_unknown(ret):
        return _fmt(ret)
    if not isinstance(ret, dict):
        return _fmt(ret)
    # An unknown limit next to stated criteria would chain em-dashes
    # ("Unknown — open question — Criteria: …"): label the limit part and
    # switch to a ";" separator instead.
    parts, sep = [], " — "
    limit = ret.get("limit")
    if not _empty_str(limit):
        if _is_unknown(limit):
            parts.append("Limit unknown — open question")
            sep = "; "
        else:
            parts.append(_fmt(limit))
    if not _empty_str(ret.get("criteria")):
        parts.append(f"Criteria: {_fmt(ret['criteria'])}")
    return sep.join(parts)


def _transfers(transfers, slug_labels=None):
    if transfers in (None, "none", []):
        return "None — no transfers to third countries or international organisations"
    if _is_unknown(transfers) or not isinstance(transfers, list):
        return _fmt(transfers)
    rows = []
    for t in transfers:
        row = _fmt(t.get("destination"))
        rcp = t.get("recipient")
        # A recipient link may be written as a vendor slug; the record shows
        # the vendor's registry name, never the register's own vocabulary.
        toks = rcp if isinstance(rcp, list) else [rcp]
        toks = [(slug_labels or {}).get(r, r) if isinstance(r, str) else r
                for r in toks if r is not None]
        rcp = ", ".join(str(r) for r in toks)
        if rcp and str(rcp).strip():
            row += f" (covers: {rcp})"
        row += f" — {_mechanism_label(t.get('mechanism'))}"
        if not _empty_str(t.get("docs")):
            row += f" ({_fmt(t['docs'])})"
        rows.append(row)
    return "; ".join(rows)


def _dpia_ref(ref):
    """Producible record cites the DPIA's existence only — screen conclusions,
    residual ratings and Art. 36 status stay in the register YAML and the DPIA
    itself; a record produced under Art. 30(4) should not volunteer them."""
    if ref in (None, "none"):
        return None
    if _is_unknown(ref):
        return _fmt(ref)
    if isinstance(ref, dict):
        text = _fmt(ref.get("file"))
        if not _empty_str(ref.get("date")):
            text += f" ({_fmt(ref['date'])})"
        return text or None
    return _fmt(ref)


def _style(doc):
    # python-docx's default template ships a w:zoom without the XSD-required
    # w:percent attribute; the public validator rejects it. Repair in place.
    settings = doc.settings.element
    ns = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    for zoom in settings.findall(f"{ns}zoom"):
        if zoom.get(f"{ns}percent") is None:
            zoom.set(f"{ns}percent", "100")
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(10)
    for section in doc.sections:
        section.page_width, section.page_height = Cm(21.0), Cm(29.7)  # A4
        section.left_margin = section.right_margin = Cm(2.0)
        footer_p = section.footer.paragraphs[0]
        footer_p.text = DRAFT_NOTICE
        footer_p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        footer_p.runs[0].font.size = Pt(8)


def _kv_table(doc, rows):
    table = doc.add_table(rows=0, cols=2)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    for label, value in rows:
        if value is None or (isinstance(value, str) and not value.strip()):
            continue
        cells = table.add_row().cells
        cells[0].text = label
        cells[1].text = value
        cells[0].width, cells[1].width = Cm(5.5), Cm(11.5)
        for run in cells[0].paragraphs[0].runs:
            run.bold = True
    return table


def _entity_rows(entity, role_label):
    who = "Controller" if role_label == "Controller" else "Processor"
    return [
        (f"{who} name", _fmt(entity.get("name"))),
        ("Contact details", _fmt(entity.get("contact"))),
        ("Representative (Art. 27)", _fmt(entity.get("representative"))),
        ("Data Protection Officer", _fmt(entity.get("dpo"))),
    ]


def _recipients(act, vendors):
    """Render the recipients list with {vendor: slug} references resolved
    against the registry (validation guarantees they resolve)."""
    recips = act.get("recipients")
    if not isinstance(recips, list):
        return _fmt(recips)
    return _fmt([resolve_recipient(r, vendors) for r in recips])


def _activity_rows(act, role_label, vendors=None):
    fp = act.get("field_provenance") or {}
    slug_labels = covers_labels(act, vendors)

    def tag(field):
        return fp.get(field)

    def row(label, field, rendered):
        t = tag(field)
        if t and rendered and f"[{t}]" not in rendered and not rendered.startswith("Unknown"):
            rendered += f" [{t}]"
        return (label, rendered)

    rows = []
    if act.get("status") != "active":
        rows.append(("Status", _fmt(act.get("status")).capitalize()))
    if role_label == "Controller":
        rows += [
            row("Purposes of processing — Art. 30(1)(b)", "purposes", _fmt(act.get("purposes"))),
            row("Lawful basis (voluntary)", "lawful_basis", _fmt(act.get("lawful_basis"))),
            row("Categories of data subjects — Art. 30(1)(c)", "data_subjects", _fmt(act.get("data_subjects"))),
            row("Source of the data (voluntary)", "data_source", _fmt(act.get("data_source"))),
            row("Categories of personal data — Art. 30(1)(c)", "data_categories", _fmt(act.get("data_categories"))),
            row("Special-category basis", "special_category_basis", _fmt(act.get("special_category_basis"))),
            row("Categories of recipients — Art. 30(1)(d)", "recipients", _recipients(act, vendors)),
            row("Third-country transfers and safeguards — Art. 30(1)(e)", "transfers", _transfers(act.get("transfers", "none"), slug_labels)),
            row("Envisaged retention — Art. 30(1)(f)", "retention", _retention(act.get("retention"))),
            row("Technical and organisational measures — Art. 30(1)(g)", "toms", _fmt(act.get("toms"))),
        ]
        if act.get("role") == "joint":
            rows.append(("Joint controllers (Art. 26 arrangement)", _fmt(act.get("joint_controllers"))))
    else:
        rows += [
            row("Controllers served — Art. 30(2)(a)", "controllers", _fmt(act.get("controllers"))),
            row("Categories of processing — Art. 30(2)(b)", "processing_categories", _fmt(act.get("processing_categories"))),
            row("Recipients / sub-processors", "recipients", _recipients(act, vendors)),
            row("Third-country transfers and safeguards — Art. 30(2)(c)", "transfers", _transfers(act.get("transfers", "none"), slug_labels)),
            row("Technical and organisational measures — Art. 30(2)(d)", "toms", _fmt(act.get("toms"))),
        ]
    dpia = _dpia_ref(act.get("dpia_ref"))
    if dpia:
        rows.append(("DPIA on file (Art. 24)", dpia))
    return rows


def render_record(reg, role_label, activities, gaps, out_path):
    entity = reg["entity"]
    juris = ", ".join(
        REGIMES[c]["label"] if c in REGIMES else str(c)
        for c in reg.get("jurisdictions", ["eu-gdpr"])
    )
    doc = Document()
    _style(doc)

    title_art = "Article 30(1)" if role_label == "Controller" else "Article 30(2)"
    doc.add_heading(f"Record of Processing Activities — {role_label}", level=0)
    p = doc.add_paragraph(f"{_fmt(entity.get('name'))} · {title_art} {juris}")
    p.runs[0].bold = True
    doc.add_paragraph(
        f"Generated {datetime.date.today().isoformat()} · Producible record "
        f"(Art. 30(4)) — contains no privileged analysis. {DRAFT_NOTICE}."
    )

    doc.add_heading("1. Identity and contacts", level=1)
    _kv_table(doc, _entity_rows(entity, role_label))

    vendors = reg.get("vendors") or {}
    doc.add_heading("2. Processing activities", level=1)
    if len(activities) > 1:
        # Navigation index: a large record is read by activity, so give the
        # reader one table to find theirs before the per-activity sections.
        index = doc.add_table(rows=1, cols=4)
        index.style = "Table Grid"
        index.alignment = WD_TABLE_ALIGNMENT.LEFT
        for cell, head in zip(index.rows[0].cells, ("Section", "Activity", "Role", "Status")):
            cell.text = head
            for run in cell.paragraphs[0].runs:
                run.bold = True
        for i, act in enumerate(activities, 1):
            cells = index.add_row().cells
            cells[0].text = f"2.{i}"
            cells[1].text = f"{_fmt(act.get('name'))} ({act.get('id')})"
            cells[2].text = str(act.get("role", ""))
            cells[3].text = _fmt(act.get("status")).capitalize()
        doc.add_paragraph()
    for i, act in enumerate(activities, 1):
        doc.add_heading(f"2.{i} {_fmt(act.get('name'))} ({act.get('id')})", level=2)
        _kv_table(doc, _activity_rows(act, role_label, vendors))

    doc.add_heading("3. Open questions", level=1)
    act_ids = {a.get("id") for a in activities}
    relevant = [_humanize_gap(g, reg) for g in gaps if _gap_relevant(g, reg, act_ids)]
    if relevant:
        doc.add_paragraph(
            "The following fields are recorded as unknown and require follow-up "
            "before this record is complete:"
        )
        for g in relevant:
            doc.add_paragraph(g, style="List Bullet")
    else:
        doc.add_paragraph("None — all fields are recorded.")
    assumed = [
        a.get("id") for a in activities
        if a.get("provenance") == "assumed" or "assumed" in (a.get("field_provenance") or {}).values()
    ]
    if assumed:
        doc.add_paragraph(
            f"Entries with assumed (unconfirmed) fields: {', '.join(map(str, assumed))}. "
            f"Confirm with the business owner and update provenance to stated."
        )

    doc.add_heading("4. Review and adoption", level=1)
    doc.add_paragraph(
        "This record is an AI-generated draft, not legal advice, and is not adopted "
        "until a human reviews and signs it. Adopted by the Data Protection Officer:"
    )
    _kv_table(doc, [("Name", " "), ("Date", " "), ("Signature", " ")])

    # Packed in memory and written atomically: the record's name is
    # predictable, so a symlink planted at it must be replaced, never followed.
    buf = io.BytesIO()
    doc.save(buf)
    try:
        write_bytes_atomic(out_path, buf.getvalue())
    except RegisterInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)


# Entity-level gaps point at the record's own row labels (see _entity_rows),
# not raw YAML paths — the DPO reads "Data Protection Officer", not "entity.dpo".
ENTITY_GAP_LABELS = {
    "name": "Entity name",
    "contact": "Contact details",
    "representative": "Representative (Art. 27)",
    "dpo": "Data Protection Officer",
}


def _humanize_gap(gap, reg):
    vm = re.match(r"register\.vendors\.([A-Za-z0-9-]+)\.(.+)", gap)
    if vm:
        slug, field = vm.group(1), vm.group(2)
        entry = (reg.get("vendors") or {}).get(slug) or {}
        name = entry.get("name") if isinstance(entry, dict) else None
        label = name if isinstance(name, str) and name.strip() else slug
        if field == "third_country":
            field = "third-country status"
        return f"vendor {label} — {field}"
    em = re.match(r"register\.entity\.(\w+)(.*)", gap)
    if em:
        label = ENTITY_GAP_LABELS.get(em.group(1), em.group(1))
        rest = em.group(2).lstrip(".")
        return f"entity: {label}" + (f" — {rest}" if rest else "")
    m = re.match(r"register\.activities\[(\d+)\]\.(.+)", gap)
    if m:
        try:
            act = reg["activities"][int(m.group(1))]
            rest = m.group(2)
            # transfers[N].field → "transfer to <destination> — field": the DPO
            # reading the record shouldn't have to count list indices.
            tm = re.match(r"transfers\[(\d+)\]\.(.+)", rest)
            if tm:
                try:
                    dest = (act.get("transfers") or [])[int(tm.group(1))].get("destination")
                    if isinstance(dest, str) and dest.strip() and not _is_unknown(dest):
                        rest = f"transfer to {dest} — {tm.group(2)}"
                except (KeyError, IndexError, TypeError, AttributeError):
                    pass
            # recipients[N].field → "recipient <name> — field", with the common
            # third_country leaf spelled out rather than left as a YAML key.
            rm = re.match(r"recipients\[(\d+)\]\.(.+)", rest)
            if rm:
                try:
                    name = (act.get("recipients") or [])[int(rm.group(1))].get("name")
                    if isinstance(name, str) and name.strip() and not _is_unknown(name):
                        field = rm.group(2)
                        if field == "third_country":
                            field = "third-country status"
                        rest = f"recipient {name} — {field}"
                except (KeyError, IndexError, TypeError, AttributeError):
                    pass
            return f"{act.get('id')}: {rest}"
        except (KeyError, IndexError, TypeError, AttributeError):
            pass
    return gap.replace("register.", "")


def _gap_relevant(gap, reg, act_ids):
    vm = re.match(r"register\.vendors\.([A-Za-z0-9-]+)\.", gap)
    if vm:
        # A vendor gap belongs to the records whose activities reference it.
        for act in reg.get("activities") or []:
            if not (isinstance(act, dict) and act.get("id") in act_ids):
                continue
            for r in act.get("recipients") or []:
                if isinstance(r, dict) and r.get("vendor") == vm.group(1):
                    return True
        return False
    m = re.search(r"activities\[(\d+)\]", gap)
    if not m:
        return True  # entity-level gap belongs in every record
    idx = int(m.group(1))
    try:
        return reg["activities"][idx].get("id") in act_ids
    except (KeyError, IndexError):
        return True


XLSX_COMMON_HEAD = ["Activity id", "Name", "Role", "Status"]

XLSX_CELL_MAX = 32767


def _xrow(values):
    values = list(values)
    # Excel's cell limit. openpyxl truncates a longer string as it is assigned,
    # without a word, so the reopen check would pass on a record that lost
    # content: refuse instead.
    for v in values:
        if isinstance(v, str) and len(v) > XLSX_CELL_MAX:
            print(f"ERROR: an xlsx cell would hold {len(v)} characters (Excel's "
                  f"limit is {XLSX_CELL_MAX}), starting {v[:60]!r} — shorten the "
                  f"field or reference the document that carries it; the .docx "
                  f"has no such limit (--format docx)", file=sys.stderr)
            sys.exit(1)
    return values


def _harden_formulas(wb):
    """Re-type every formula-inferred cell as a literal string (CWE-1236).

    openpyxl infers a formula from any string beginning with "=" (its
    Cell._bind_value), so a semi-trusted register/vendor/sheet value such as
    '=HYPERLINK(...)' would be stored as a live formula. Forcing the cell type
    to string keeps "values are data, never executed" on the xlsx side without
    altering the text: an apostrophe prefix (the previous approach) is stored
    in the string by openpyxl, so phone numbers and bulleted values rendered
    with a stray "'" in a producible Art. 30 record. xlsx cells are typed, so
    the CSV-era "+ - @" DDE triggers are inert in a string cell and need no
    handling. Reopened with openpyxl the cell stays data_type "s" — the reader
    binds the stored type, it does not re-infer."""
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == "f" and isinstance(c.value, str):
                    c.data_type = "s"


def render_xlsx(reg, role_sets, gaps, out_path):
    """Render the register as one workbook: a Record cover sheet, one sheet per
    role present, and an Open questions sheet. Same producible posture and the
    same humanization as the docx path (shared row-building helpers)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    entity = reg["entity"]
    vendors = reg.get("vendors") or {}
    juris = ", ".join(
        REGIMES[c]["label"] if c in REGIMES else str(c)
        for c in reg.get("jurisdictions", ["eu-gdpr"])
    )
    wb = Workbook()

    cover = wb.active
    cover.title = "Record"
    cover.append(["Record of Processing Activities"])
    cover["A1"].font = Font(bold=True, size=14)
    cover.append(_xrow([f"{_fmt(entity.get('name'))} · {juris}"]))
    cover.append([f"Generated {datetime.date.today().isoformat()} · Producible record "
                  f"(Art. 30(4)) — contains no privileged analysis."])
    cover.append([DRAFT_NOTICE])
    cover.append([])
    cover.append(_xrow(["Entity name", _fmt(entity.get("name"))]))
    for label, value in _entity_rows(entity, "Controller")[1:]:
        cover.append(_xrow([label, value]))
    cover.append([])
    cover.append(["Review and adoption", "This record is an AI-generated draft, not "
                  "legal advice, and is not adopted until a human reviews and signs it."])
    cover.column_dimensions["A"].width = 32
    cover.column_dimensions["B"].width = 90

    all_ids = set()
    for role_label, activities in role_sets:
        if not activities:
            continue
        all_ids |= {a.get("id") for a in activities}
        ws = wb.create_sheet(role_label)
        # Fixed column order: the union of _activity_rows labels in first-seen
        # order, so the sheet matches the docx record field for field.
        columns = []
        per_act = []
        for act in activities:
            rows = dict(_activity_rows(act, role_label, vendors))
            rows.pop("Status", None)
            per_act.append((act, rows))
            for label in rows:
                if label not in columns:
                    columns.append(label)
        head = XLSX_COMMON_HEAD + columns
        ws.append(_xrow(head))
        for cell in ws[1]:
            cell.font = Font(bold=True)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
        for act, rows in per_act:
            ws.append(_xrow([
                str(act.get("id", "")), _fmt(act.get("name")),
                str(act.get("role", "")), _fmt(act.get("status")).capitalize(),
            ] + [rows.get(label, "") for label in columns]))
        for col_idx in range(1, len(head) + 1):
            ws.column_dimensions[get_column_letter(col_idx)].width = \
                14 if col_idx <= 4 else 40
        for row in ws.iter_rows(min_row=2):
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "C2"
        ws.append([])
        ws.append([DRAFT_NOTICE])

    qs = wb.create_sheet("Open questions")
    qs.append(["Open question"])
    qs["A1"].font = Font(bold=True)
    relevant = [_humanize_gap(g, reg) for g in gaps if _gap_relevant(g, reg, all_ids)]
    for g in relevant:
        qs.append(_xrow([g]))
    if not relevant:
        qs.append(["None — all fields are recorded."])
    assumed = [a.get("id") for _, acts in role_sets for a in acts
               if a.get("provenance") == "assumed"
               or "assumed" in (a.get("field_provenance") or {}).values()]
    if assumed:
        qs.append(_xrow([f"Entries with assumed (unconfirmed) fields: {', '.join(map(str, assumed))}. "
                   f"Confirm with the business owner and update provenance to stated."]))
    qs.append([DRAFT_NOTICE])
    qs.column_dimensions["A"].width = 110

    _harden_formulas(wb)
    buf = io.BytesIO()
    wb.save(buf)
    try:
        write_bytes_atomic(out_path, buf.getvalue())
    except RegisterInputError as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
    # Mechanical check, mirroring the docx OOXML gate: the written workbook
    # must reopen cleanly; a file openpyxl cannot parse exits 2.
    from openpyxl import load_workbook
    try:
        load_workbook(out_path)
    except Exception as exc:  # noqa: BLE001 — any parse failure is a rejection
        print(f"xlsx validation FAILED for {out_path.name}: {exc}", file=sys.stderr)
        sys.exit(2)
    print(f"xlsx validation passed: {out_path.name}")


BUNDLED_CHECK = Path(__file__).resolve().parent / "check_ooxml.py"


def _run_bundled_check(files, why):
    """Well-formedness floor when the full OOXML validator is unavailable.

    Never skip: a document Word cannot open must not ship with exit 0 just
    because CI lacks the skills image. The bundled check (stdlib XML parse of
    every part) catches the control-character and broken-markup class; the
    full validator, wherever present, still runs instead of it."""
    print(f"note: full docx validator unavailable ({why}); running the bundled "
          f"well-formedness check instead", file=sys.stderr)
    for f in files:
        proc = subprocess.run(
            [sys.executable, str(BUNDLED_CHECK), str(Path(f).resolve())],
            capture_output=True, text=True,
        )
        if proc.returncode != 0:
            print(f"docx validation FAILED for {f.name}:\n{proc.stdout}{proc.stderr}", file=sys.stderr)
            sys.exit(2)
        print(f"docx validation passed: {f.name} (well-formedness check)")


def run_docx_validator(files, validator, skip):
    if skip:
        return
    if not validator.is_file():
        _run_bundled_check(files, f"not found at {validator}")
        return
    # Probe the validator once: its imports run before argument parsing, so a
    # clean --help proves it can launch. A validator that cannot run (missing
    # dependency, broken install) falls back to the bundled check;
    # string-matching the traceback is unreliable ("ModuleNotFoundError:"
    # contains "Error:").
    probe = subprocess.run(
        [sys.executable, validator.name, "--help"],
        cwd=validator.parent, capture_output=True, text=True,
    )
    if probe.returncode != 0:
        _run_bundled_check(files, f"cannot run: {probe.stderr.strip()[:200]}")
        return
    for f in files:
        # Absolute path: the subprocess runs from the validator's directory, so
        # a relative --outdir path would not resolve there.
        proc = subprocess.run(
            [sys.executable, validator.name, str(Path(f).resolve())],
            cwd=validator.parent, capture_output=True, text=True,
        )
        if proc.returncode != 0:
            print(f"docx validation FAILED for {f.name}:\n{proc.stdout}{proc.stderr}", file=sys.stderr)
            sys.exit(2)
        print(f"docx validation passed: {f.name}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("register")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--role", choices=["controller", "processor", "all"], default="all")
    ap.add_argument("--format", choices=["docx", "xlsx", "both"], default="docx",
                    help="output format: Word record(s), spreadsheet workbook, or both")
    ap.add_argument("--activity",
                    help="comma-separated activity id(s) — render only these")
    ap.add_argument("--include-retired", action="store_true",
                    help="render retired activities too (default: current processing only)")
    ap.add_argument("--strict", action="store_true",
                    help="refuse to render while open gaps (unknown values) remain")
    ap.add_argument("--validator", type=Path, default=DEFAULT_VALIDATOR)
    ap.add_argument("--no-validate", action="store_true", help="skip docx OOXML validation")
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
        # Counsel-side only: shown in chat via stderr, never rendered into the record.
        print(f"WARNING (counsel-side): {w}", file=sys.stderr)
    if args.strict and gaps:
        for g in gaps:
            print(f"GAP (open question): {g}", file=sys.stderr)
        print("ERROR: --strict render refused while open gaps remain", file=sys.stderr)
        sys.exit(1)

    outdir = Path(args.outdir)
    try:
        outdir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        # An --outdir naming an existing file, or an unwritable parent, is a
        # clean input error — never a traceback.
        print(f"ERROR: cannot use --outdir {outdir}: {exc}", file=sys.stderr)
        sys.exit(1)
    # Capped: a long entity name must not push the filename past the OS limit.
    entity_slug = make_entity_slug(reg["entity"]["name"])
    today = datetime.date.today().isoformat()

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
        print(f"note: partial record — {len(acts)} of {len(known)} activities "
              f"rendered ({', '.join(wanted)})")
    if not args.include_retired:
        retired = [a.get("id") for a in acts if a.get("status") == "retired"]
        acts = [a for a in acts if a.get("status") != "retired"]
        if retired:
            print(f"note: {len(retired)} retired activit{'y' if len(retired)==1 else 'ies'} "
                  f"kept in register, excluded from record: {', '.join(map(str, retired))}")
    controller_acts = [a for a in acts if a.get("role") in ("controller", "joint")]
    processor_acts = [a for a in acts if a.get("role") == "processor"]
    role_sets = []
    if args.role in ("controller", "all") and controller_acts:
        role_sets.append(("Controller", controller_acts))
    if args.role in ("processor", "all") and processor_acts:
        role_sets.append(("Processor", processor_acts))

    if not role_sets:
        print(f"ERROR: no activities with role {args.role!r} in register", file=sys.stderr)
        sys.exit(1)

    written = []
    # The workbook renders first: it is the format that can refuse the input
    # (Excel's cell limit), so a refusal leaves no half-written record set.
    if args.format in ("xlsx", "both"):
        path = outdir / f"RoPA_{entity_slug}_{today}.xlsx"
        if path.exists():
            print(f"note: overwriting existing {path.name}")
        render_xlsx(reg, role_sets, gaps, path)
        written.append(path)
    if args.format in ("docx", "both"):
        docs = []
        for role_label, role_acts in role_sets:
            path = outdir / f"RoPA_{entity_slug}_{role_label}_{today}.docx"
            if path.exists():
                print(f"note: overwriting existing {path.name}")
            render_record(reg, role_label, role_acts, gaps, path)
            docs.append(path)
        run_docx_validator(docs, args.validator, args.no_validate)
        written.extend(docs)
    for f in written:
        print(f"wrote {f}")


if __name__ == "__main__":
    main()
