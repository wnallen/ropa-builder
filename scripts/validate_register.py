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
import datetime
import hashlib
import json
import os
import re
import sys
import tempfile
import unicodedata
from pathlib import Path

MAX_REGISTER_BYTES = 5 * 1024 * 1024  # size cap before parse (large-file guard)

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Error: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(1)


class RegisterInputError(Exception):
    """A clean, user-facing input error — carries a message, never a traceback.

    Every semi-trusted load raises this instead of letting a raw exception
    reach stderr, so the tools keep their "fail clean, never a Traceback"
    contract (and --json consumers still get parseable output) on malformed
    or hostile input.
    """


class _HardenedLoader(yaml.SafeLoader):
    """SafeLoader that additionally refuses YAML anchors/aliases.

    yaml.safe_load blocks arbitrary object construction but NOT resource
    exhaustion. A few hundred bytes of nested aliases —
    ``a0: &a0 [x,x]``, ``a1: &a1 [*a0,*a0]``, … — share objects cheaply at
    parse time, so the byte-size cap (which runs before the parser) never
    sees a problem; but the moment anything walks the tree (validation,
    rendering, diff) the structure fans out exponentially and hangs or
    OOMs the process. Registers have no legitimate need for anchors, so we
    refuse them outright rather than try to bound the fan-out after the
    fact.
    """

    def compose_node(self, parent, index):
        if self.check_event(yaml.events.AliasEvent):
            raise RegisterInputError(
                "YAML anchors/aliases (& / *) are not permitted in a register "
                "— they let a sub-kilobyte file expand to exhaust memory; "
                "write the value inline"
            )
        return super().compose_node(parent, index)

    def construct_mapping(self, node, deep=False):
        # PyYAML resolves a repeated key silently, last one wins. In a register
        # that means a second `recipients:` line quietly replaces the first —
        # and with it the third-country recipient the transfer gate would have
        # caught. A duplicate key is always an authoring error; refuse it.
        seen = set()
        for key_node, _ in node.value:
            key = self.construct_object(key_node, deep=deep)
            try:
                dup = key in seen
            except TypeError:
                continue  # unhashable key: the shape checks report it
            if dup:
                raise RegisterInputError(
                    f"duplicate key {key!r} at line {key_node.start_mark.line + 1} "
                    f"— a repeated key silently replaces the earlier value"
                )
            seen.add(key)
        return super().construct_mapping(node, deep=deep)


class _NoAliasDumper(yaml.SafeDumper):
    """SafeDumper that never emits anchors/aliases, so the tool's own output
    always re-loads under _HardenedLoader (shared object references in a
    register dict would otherwise round-trip as aliases)."""

    def ignore_aliases(self, data):
        return True


def _read_capped_text(path, kind, max_bytes):
    """Return the UTF-8 text of `path` under the size cap, or raise
    RegisterInputError (missing file, oversized, or non-UTF-8)."""
    try:
        if os.path.getsize(path) > max_bytes:
            raise RegisterInputError(
                f"{kind} exceeds {max_bytes} bytes — refusing to parse"
            )
        raw = open(path, "rb").read()
    except FileNotFoundError:
        raise RegisterInputError(f"file not found: {path}")
    except OSError as exc:
        raise RegisterInputError(f"cannot read {kind}: {exc}")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise RegisterInputError(
            f"{kind} is not UTF-8 — re-save it as UTF-8 and retry"
        )


def load_capped_yaml(path, kind="register", max_bytes=MAX_REGISTER_BYTES):
    """Load YAML from `path` with every semi-trusted-input guard applied:
    size cap, UTF-8 decode, anchor/alias refusal (alias-expansion DoS), and
    a bounded-nesting guard. Returns the parsed object (callers check its
    shape) or raises RegisterInputError with a clean message."""
    text = _read_capped_text(path, kind, max_bytes)
    try:
        return yaml.load(text, Loader=_HardenedLoader)
    except RegisterInputError:
        raise
    except RecursionError:
        raise RegisterInputError(
            f"{kind} nests too deeply — refusing to parse (possible "
            "denial-of-service input)"
        )
    except yaml.YAMLError as exc:
        raise RegisterInputError(f"YAML parse error: {exc}")


def load_capped_json(path, kind, max_bytes):
    """Load JSON from `path` with the same size / UTF-8 / bounded-nesting
    guards. Returns the parsed object or raises RegisterInputError."""
    text = _read_capped_text(path, kind, max_bytes)
    try:
        return json.loads(text)
    except RecursionError:
        raise RegisterInputError(
            f"{kind} nests too deeply — refusing to parse (possible "
            "denial-of-service input)"
        )
    except json.JSONDecodeError as exc:
        raise RegisterInputError(f"{kind} parse error: {exc}")


def entity_slug(name):
    """Filename-safe slug of the entity name, shared by build and export.

    Letters, digits and combining marks of any script are kept, so a Chinese,
    Arabic or Thai entity name no longer collapses to the same "Entity" slug
    (two such registers in one --outdir overwrote each other's records).
    Capped at 80 characters and 120 UTF-8 bytes so the full filename stays
    under the 255-byte component limit. A name with no letters at all falls
    back to "Entity" plus a short hash of the name, still distinct."""
    text = unicodedata.normalize("NFC", str(name))
    slug = "".join(c if unicodedata.category(c)[0] in "LNM" else "_" for c in text)
    slug = re.sub(r"_+", "_", slug).strip("_")[:80]
    slug = slug.encode("utf-8")[:120].decode("utf-8", "ignore").rstrip("_")
    if not slug:
        slug = "Entity_" + hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:8]
    return slug


def write_bytes_atomic(out_path, data):
    """Write `data` (bytes) to `out_path` without ever writing through a
    symlink planted there.

    Rendered records and exports have fully predictable names
    (RoPA_<entity>_<Role>_<date>.docx), so anyone with write access to a
    shared output directory could pre-plant a link at that name and have the
    next run overwrite its target. The bytes go to an exclusively created,
    randomly named sibling temp file and os.replace swaps the directory entry,
    so a link at out_path is replaced, never followed. Raises
    RegisterInputError on filesystem failure (clean exit 1 for the caller)."""
    out_path = Path(out_path)
    tmp_path = None
    try:
        fd, name = tempfile.mkstemp(prefix=f".{out_path.name}.", suffix=".tmp",
                                    dir=str(out_path.parent))
        tmp_path = Path(name)
        with os.fdopen(fd, "wb") as fh:
            fh.write(data)
        os.chmod(tmp_path, 0o644)  # mkstemp creates 0600; the file is a deliverable
        os.replace(tmp_path, out_path)
        tmp_path = None
    except OSError as exc:
        raise RegisterInputError(f"cannot write {out_path}: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def write_validated_register(out_path, reg):
    """Write `reg` to `out_path` only if it validates.

    The YAML is written to a sibling temp file, validated there, and moved
    into place with os.replace only when it carries no errors and no
    contradictions — an importer must never leave an invalid register where a
    deliverable belongs. Returns (errors, contradictions, gaps, warnings,
    written). Filesystem failures raise RegisterInputError (clean exit 1 for
    the caller, never a traceback)."""
    out_path = Path(out_path)
    tmp_path = None
    try:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        # Exclusive create with a random name (O_CREAT|O_EXCL, never following
        # a symlink): a predictable "<out>.tmp" could be pre-planted as a
        # symlink by anyone with write access to the output directory and the
        # write would follow it. The final os.replace swaps the directory
        # entry itself, so a symlink sitting at out_path is replaced, not
        # written through.
        fd, name = tempfile.mkstemp(prefix=f".{out_path.name}.", suffix=".tmp",
                                    dir=str(out_path.parent))
        tmp_path = Path(name)
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(dump_yaml(reg))
    except OSError as exc:
        raise RegisterInputError(f"cannot write {out_path}: {exc}") from exc
    try:
        errors, contradictions, gaps, warnings, _ = validate(str(tmp_path))
        if errors or contradictions:
            return errors, contradictions, gaps, warnings, False
        os.chmod(tmp_path, 0o644)  # mkstemp creates 0600; the register is a deliverable
        os.replace(tmp_path, out_path)
        return errors, contradictions, gaps, warnings, True
    except OSError as exc:
        raise RegisterInputError(f"cannot write {out_path}: {exc}") from exc
    finally:
        if tmp_path is not None:
            try:
                tmp_path.unlink()
            except OSError:
                pass


def dump_yaml(obj):
    """Serialize a register-shaped object to YAML text that always re-loads
    under _HardenedLoader (no anchors/aliases)."""
    return yaml.dump(obj, Dumper=_NoAliasDumper, sort_keys=False,
                     allow_unicode=True)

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
                "instruments — record the Brazil-leg instrument in docs "
                "(Res. 19/2024 CCPs; EU/EEA adequacy under Res. 32/2026)",
    },
    "ch-fadp": {
        "label": "Switzerland revFADP (Art. 12)", "overlay": True,
        "note": "exemption is <250 employees + low-risk processing (DPO "
                "Art. 24) — broader than Art. 30(5); Federal Council adequacy "
                "list governs (incl. Swiss–US DPF since 2024-09-15), not "
                "the EU list; dpo maps to the Art. 10 advisor (voluntary — "
                "'none' is lawful)",
    },
    "cn-pipl": {
        "label": "China PIPL (event-driven records)", "overlay": True,
        "note": "NO general Art. 30-style register duty — records are "
                "event-driven (PIPIA reports + handling records kept ≥3 years, "
                "Arts. 55/56; sharing/entrustment records ≥3 years, Network "
                "Data Regs Art. 12); thresholds run on data-subject volume, "
                "never headcount; simplified measures for handlers of fewer "
                "than 100,000 individuals since 2026-09-01; transfer mechanisms are CAC "
                "assessment/standard contract/certification with volume bands",
    },
    "tr-kvkk": {
        "label": "Türkiye KVKK (Art. 16 VERBIS)", "overlay": True,
        "note": "VERBIS is a PUBLIC registration duty (filed before "
                "processing, changes within 7 days), fed by an internal "
                "processing inventory — per-purpose retention maxima and "
                "security measures are declared publicly; exemption thresholds "
                "are Board-set and move (re-check the module's banner); GDPR "
                "mechanism slugs do not name the Art. 9 instruments",
    },
    "sa-pdpl": {
        "label": "Saudi Arabia PDPL (Art. 31)", "overlay": True,
        "note": "records duty is statutory (Art. 31 + Implementing Regulation "
                "Art. 33), record kept for processing duration + 5 years and "
                "produced to SDAIA on request; no small-entity derogation; "
                "qualified National Register filing for some controllers; "
                "KSA transfer vocabulary (SCCs, Binding Common Rules, "
                "accreditation) — volatility banner active",
    },
    "th-pdpa": {
        "label": "Thailand PDPA (ss. 39-40)", "overlay": True,
        "note": "record must also log REJECTED data-subject requests with "
                "reasons and is inspectable by data subjects, not only the "
                "regulator; SME exemption is employee- or revenue-based but "
                "fails for non-occasional, risky or sensitive processing "
                "(and never lifts the rejection log); secondary sources report it "
                "covers processors too since 2025-01-09 (Gazette text not read)",
    },
    "za-popia": {
        "label": "South Africa POPIA (s. 17 / PAIA manual)", "overlay": True,
        "note": "the s. 17 documentation lives in the PAIA s. 51 manual — a "
                "PUBLIC document (website + on request), the opposite "
                "production posture from Art. 30(4); no size exemption since "
                "2022-01-01; s. 72 transfer grounds are their own vocabulary "
                "(no adequacy list, no SCC regime); juristic persons are "
                "data subjects",
    },
    "ca-qc-law25": {
        "label": "Québec Law 25 (P-39.1)", "overlay": True,
        "note": "NO register-of-processing mandate — never present the "
                "record as a Québec legal requirement; the mandatory register "
                "is the s. 3.8 confidentiality-incident log (5-year entries); "
                "every out-of-Québec communication needs a s. 17 assessment "
                "+ written agreement, not a GDPR instrument slug",
    },
}
ROLES = {"controller", "processor", "joint"}
STATUSES = {"active", "planned", "retired"}
PROVENANCE = re.compile(r"^(stated|assumed|imported:[a-z0-9-]+)$")
# Closed vocabulary. The Art. 49 derogations are enumerated (Art. 49(1)(a)–(g)
# and the 49(1) second-subparagraph legitimate-interests route) — the same
# eight slugs export_ropa.py maps to DPV concepts — so a made-up
# "art49-because-we-said-so" is a validation error, never a silent pass.
ART49_DEROGATIONS = (
    "consent", "contract", "conclusion-of-contract", "public-interest",
    "legal-claims", "vital-interests", "public-register", "legitimate-interests",
)
TRANSFER_MECHANISMS = re.compile(
    r"^(adequacy|dpf|sccs|bcrs|art49-(?:" + "|".join(ART49_DEROGATIONS)
    + r")|idta|uk-addendum|unknown)\Z"
)
# A retention "limit" that states no actual limit. A bare "as long as" is not
# vague on its own: "as long as the employment contract lasts" ties the limit
# to a determinable event, which Art. 30(1)(f) accepts.
VAGUE_RETENTION = re.compile(
    r"as long as (?:is |it is |we )?(?:necessary|needed|required|appropriate|useful)"
    r"|as needed|necessary|indefinite|tbd|to be determined|until no longer"
    r"|permanent|forever|in perpetuity|no (?:fixed |set )?(?:time )?limit",
    re.IGNORECASE,
)
# A review cadence ("reviewed every 12 months") is not a retention period:
# stripped before CONCRETE_PERIOD looks for one. Bounded like CONCRETE_PERIOD.
REVIEW_PERIOD = re.compile(
    r"\b(?:every|each)\s{1,5}(?:\d{1,6}\s{0,5})?"
    r"(?:calendar\s+|business\s+|working\s+)?(?:hour|day|week|month|year)s?\b",
    re.IGNORECASE,
)
# A concrete period anywhere in the limit ("6 months", "7 years") defeats the
# vagueness flag — "7 years as necessary for tax law" states an actual limit.
# Anchored to the start of a digit run and bounded: an unbounded `\d+` tried
# at every offset of a long digit run backtracks quadratically, so a
# `retention.limit` of a megabyte of digits (well under the loader's cap)
# stalled every script for hours. A period longer than six digits is not a
# retention period anyone states.
CONCRETE_PERIOD = re.compile(
    r"(?<!\d)\d{1,6}\s*(?:calendar\s+|business\s+|working\s+)?(?:hour|day|week|month|year)s?\b",
    re.IGNORECASE,
)
UNKNOWN = re.compile(r"^\s*unknown\s*\Z", re.IGNORECASE)
# \Z, not $: "$" also matches before a trailing newline, which then lands in
# the record. Calendar validity is checked by is_iso_date().
ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")
# dpia_ref keys the schema defines (references/register-schema.md); anything
# else is a typo the renderer would silently drop.
DPIA_REF_KEYS = {"file", "date", "screen", "residual_summary", "art36"}


def is_iso_date(value):
    """True for a string that is a real YYYY-MM-DD calendar date."""
    if not (isinstance(value, str) and ISO_DATE.match(value)):
        return False
    try:
        datetime.date.fromisoformat(value)
    except ValueError:
        return False
    return True
VENDOR_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
# Keys a vendor-referencing recipient entry may carry. The registry is
# authoritative for name and third-country status — a local override would
# reintroduce the per-activity drift the registry exists to remove.
VENDOR_REF_KEYS = {"vendor", "note"}
VENDOR_KEYS = {"name", "third_country", "contact", "docs"}
# Activity ids are slugs: they become the export's "#id" node, the
# comma-separated --activity selector and the dpia_ref join key. "entity" is
# the export's own node id, so an activity may not take it.
ACTIVITY_ID = VENDOR_SLUG
RESERVED_IDS = {"entity"}
# Keys of the small fixed mappings the schema defines. Anything else would be
# silently dropped from the rendered record yet carried into the export.
RETENTION_KEYS = {"limit", "criteria"}
PERSON_KEYS = {"name", "email", "contact"}
DATA_CATEGORY_KEYS = {"name", "special_category"}
SPECIAL_CATEGORIES = ("art9", "art10")
# Free-text list fields: a string, or a list of strings. A YAML `yes` inside
# the list would otherwise render as "True".
TEXT_LIST_FIELDS = ("purposes", "data_subjects", "processing_categories",
                    "controllers")
UK_ONLY_MECHANISMS = ("idta", "uk-addendum")

# --- DPV concepts (optional annotation layer, schema v1 additive) ------------
# An activity may carry `concepts: {field: [DPV IRIs or CURIEs]}` — machine-
# readable interoperability tags for export_ropa.py. Tags are annotations,
# never facts: the free-text field remains the record, and validation is
# vocabulary-only (the tag must exist in the vendored DPV snapshot and sit in
# the right concept family for its field). YAML-only — never rendered into the
# producible record.
DPV_SNAPSHOT_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "references", "dpv",
    "dpv-concepts.yaml",
)
# register field → required DPV concept family (snapshot category vocabulary)
CONCEPT_FIELDS = {
    "purposes": "purpose",
    "processing_categories": "processing",
    "data_categories": "personal-data",
    "data_subjects": "data-subject",
    "lawful_basis": "legal-basis",
    "special_category_basis": "legal-basis",
    "toms": "tom",
}
_dpv_cache = None


# The snapshot's namespace block and version, pinned here so the export can
# expand CURIEs without parsing the 110 KB concept file on every run (the
# pure-Python loader takes ~0.2 s for it). load_dpv_snapshot() verifies the
# file still agrees, so the two cannot drift silently; the regression suite
# pins the same.
DPV_VERSION = "2.1"
DPV_NAMESPACES = {
    "dpv": "https://w3id.org/dpv#",
    "eu-gdpr": "https://w3id.org/dpv/legal/eu/gdpr#",
    "pd": "https://w3id.org/dpv/pd#",
}


def load_dpv_snapshot():
    """Load the vendored DPV concept snapshot (cached). Returns
    {"namespaces": {prefix: ns}, "concepts": {curie: {label, category}}} or
    raises RegisterInputError — callers surface it only when a register
    actually uses concepts, so registers without tags never pay the cost."""
    global _dpv_cache
    if _dpv_cache is None:
        snap = load_capped_yaml(DPV_SNAPSHOT_PATH, "DPV snapshot")
        if not (isinstance(snap, dict)
                and isinstance(snap.get("namespaces"), dict)
                and isinstance(snap.get("concepts"), dict)):
            raise RegisterInputError(
                f"DPV snapshot at {DPV_SNAPSHOT_PATH} is malformed — "
                f"regenerate it per references/dpv/dpv-snapshot.md"
            )
        if snap["namespaces"] != DPV_NAMESPACES \
                or str(snap.get("dpv_version")) != DPV_VERSION:
            raise RegisterInputError(
                f"DPV snapshot at {DPV_SNAPSHOT_PATH} disagrees with the pinned "
                f"DPV_NAMESPACES/DPV_VERSION in validate_register.py — update "
                f"both together per references/dpv/dpv-snapshot.md"
            )
        _dpv_cache = snap
    return _dpv_cache


def normalize_dpv(value, namespaces):
    """Normalize a DPV tag (full IRI or prefix:Term CURIE) to the snapshot's
    CURIE form. Returns (curie, None) or (None, error_message)."""
    if not isinstance(value, str) or not value.strip():
        return None, "must be a non-empty string (DPV IRI or prefix:Term)"
    v = value.strip()
    if v.startswith(("http://", "https://")):
        for prefix, ns in namespaces.items():
            if v.startswith(ns) and len(v) > len(ns):
                return f"{prefix}:{v[len(ns):]}", None
        return None, (
            f"{v!r} is outside the vendored DPV modules "
            f"({', '.join(sorted(namespaces))}) — other DPV extensions are "
            f"not covered; extend the snapshot per "
            f"references/dpv/dpv-snapshot.md, never tag uncovered vocabulary"
        )
    if ":" in v:
        prefix = v.split(":", 1)[0]
        if prefix in namespaces:
            return v, None
        return None, (
            f"{v!r} uses unknown prefix {prefix!r} — vendored modules: "
            f"{', '.join(sorted(namespaces))}"
        )
    return None, (
        f"{v!r} is neither a DPV IRI nor a prefix:Term CURIE "
        f"(e.g. dpv:PersonnelHiring)"
    )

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


# Characters XML 1.0 forbids. python-docx raises on them and openpyxl refuses
# the cell, both as tracebacks after validation has passed; \v and \f are
# common in text pasted from PDFs, so name the path rather than crash later.
# Lone surrogates (a "\\uD800" escape in a double-quoted YAML string) cannot be
# encoded as UTF-8 at all, so the export would crash on them too.
_XML_FORBIDDEN = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")


def _walk_text(node, path, errors):
    """Reject XML-forbidden characters in any string, and non-string mapping
    keys (a YAML date key breaks the JSON-LD export and renders as garbage)."""
    if isinstance(node, str):
        if _XML_FORBIDDEN.search(node):
            errors.append(
                f"{path}: contains a control character that cannot appear in a "
                f"Word or Excel record — remove it (text pasted from a PDF often "
                f"carries \\v or \\f)"
            )
    elif isinstance(node, dict):
        for k, v in node.items():
            if not isinstance(k, str):
                errors.append(f"{path}: key {k!r} must be a string")
                continue
            _walk_text(v, f"{path}.{k}", errors)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            _walk_text(v, f"{path}[{i}]", errors)


def _empty(value):
    if value is None:
        return True
    if isinstance(value, str) and not value.strip():
        return True
    if isinstance(value, (list, dict)) and len(value) == 0:
        return True
    return False


def resolve_recipient(recipient, vendors):
    """Resolve a recipients[] entry against the vendors registry.

    A `{vendor: slug}` reference resolves to the registry entry (with any
    `note` appended to the rendered name); anything else passes through
    unchanged. Returns the entry as recorded — dangling references resolve to
    None and are reported as errors by validate(), so callers after a clean
    validation never see None.
    """
    if isinstance(recipient, dict) and "vendor" in recipient:
        entry = (vendors or {}).get(recipient["vendor"])
        if not isinstance(entry, dict):
            return None
        resolved = dict(entry)
        if isinstance(recipient.get("note"), str) and recipient["note"].strip():
            resolved["name"] = f"{entry.get('name')} ({recipient['note']})"
        return resolved
    return recipient


def covers_labels(act, vendors, with_note=False):
    """slug -> vendor label, for this activity's own `{vendor: slug}` recipients.

    A `transfers[].recipient` link may name its recipient by vendor slug (the
    validator accepts a name or a slug). The slug is register vocabulary, so
    renderers resolve it: the producible record shows the vendor's registry
    name, and the export shows the same label it gives that recipient under
    `dpv:hasRecipient` (`with_note=True`) so the two join. A token that is not
    a slug of this activity passes through unchanged at the call site.
    """
    labels = {}
    for raw in act.get("recipients") or []:
        if not (isinstance(raw, dict) and isinstance(raw.get("vendor"), str)):
            continue
        resolved = resolve_recipient(raw if with_note else {"vendor": raw["vendor"]}, vendors)
        if isinstance(resolved, dict) and isinstance(resolved.get("name"), str):
            labels[raw["vendor"]] = resolved["name"]
    return labels


def validate(register_path):
    """Return (errors, contradictions, gaps, warnings, register_dict_or_None)."""
    errors, contradictions, gaps, warnings = [], [], [], []
    try:
        reg = load_capped_yaml(register_path, "register")
    except RegisterInputError as exc:
        return [str(exc)], [], [], [], None
    if not isinstance(reg, dict):
        return ["register root must be a mapping"], [], [], [], None

    _walk_text(reg, "register", errors)
    if errors:
        # Text the renderers cannot write is not worth checking further.
        return errors, [], [], [], reg

    sv = reg.get("schema_version")
    if isinstance(sv, (bool, list, dict)) or sv not in SCHEMA_VERSIONS:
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
    if not _empty(entity.get("contact")) \
            and not isinstance(entity.get("contact"), (str, dict)):
        errors.append("entity.contact must be a string or a mapping")
    # dpo / representative: mandatory keys, but "none" / "not_required" are
    # valid values — the record must state the position, not leave it blank.
    for field in ("dpo", "representative"):
        # Present but blank (null, "") silently dropped the row from the
        # record; a YAML bare `no` rendered "Representative (Art. 27): False".
        if field not in entity or _empty(entity.get(field)):
            errors.append(
                f"entity.{field} must be present and non-empty — use the "
                f"string 'none' or 'not_required' if not designated"
            )
        elif isinstance(entity.get(field), dict):
            person = entity[field]
            extra = sorted(set(person) - PERSON_KEYS)
            if extra:
                errors.append(
                    f"entity.{field} has unknown key(s) {extra} — use "
                    f"{{name, email, contact}}"
                )
            if _empty(person.get("name")) or not isinstance(person.get("name"), str):
                errors.append(f"entity.{field}.name must be a non-empty string")
        elif not (isinstance(entity.get(field), str)
                  and (entity[field] in ("none", "not_required")
                       or _is_unknown(entity[field]))):
            errors.append(
                f"entity.{field} must be a mapping {{name, email, contact}} or "
                f"one of 'none', 'not_required', 'unknown', got "
                f"{entity.get(field)!r} — quote the value if YAML read it as a "
                f"boolean or date"
            )

    juris = reg.get("jurisdictions", ["eu-gdpr"])
    if not isinstance(juris, list) or not juris:
        errors.append("jurisdictions must be a non-empty list")
        juris = []
    for code in juris:
        if not isinstance(code, str):
            errors.append(f"jurisdictions: {code!r} must be a regime code string")
        elif code not in REGIMES:
            errors.append(
                f"jurisdiction {code!r} not covered (registry: "
                f"{', '.join(REGIMES)}) — record it on the GDPR spine and flag "
                f"the coverage gap in the delivery summary; never pretend coverage"
            )
        elif REGIMES[code]["overlay"]:
            # One line per regime: the module carries the substance, and this
            # warning is re-emitted by build and export, so a long note here
            # is paid three times in the agent's context.
            warnings.append(
                f"regime {code} declared — read references/jurisdictions/{code}.md "
                f"before intake and delivery; the register records on the GDPR "
                f"spine. (Counsel-side flag: not rendered into the record.)"
            )

    # --- vendors registry (optional, shared recipients) --------------------
    # One entry per vendor, referenced from activities as {vendor: slug} —
    # the registry is the single source of truth for the vendor's name and
    # third-country status, so a large register cannot drift copy by copy.
    vendors = reg.get("vendors")
    if vendors is not None and not isinstance(vendors, dict):
        errors.append("vendors must be a mapping of slug → {name, third_country, ...}")
        vendors = {}
    vendors = vendors or {}
    for slug, v in vendors.items():
        if not (isinstance(slug, str) and VENDOR_SLUG.match(slug)):
            errors.append(f"vendors: slug {slug!r} must be a lowercase-alphanumeric-hyphen slug")
        if not isinstance(v, dict):
            errors.append(f"vendors.{slug}: must be a mapping with name and third_country")
            continue
        if _empty(v.get("name")) or not isinstance(v.get("name"), str):
            errors.append(f"vendors.{slug}: name is mandatory (non-empty string)")
        tc = v.get("third_country")
        if not (tc is True or tc is False or _is_unknown(tc)):
            errors.append(
                f"vendors.{slug}: third_country must be true, false, or the "
                f"explicit value 'unknown' — the registry entry states it once "
                f"for every referencing activity"
            )
        unknown_keys = set(v) - VENDOR_KEYS
        if unknown_keys:
            errors.append(f"vendors.{slug}: unknown key(s) {sorted(unknown_keys)}")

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
        elif not isinstance(aid, str):
            # An integer id collides with its quoted twin in the JSON-LD @id
            # and cannot be joined into the assumed-fields note.
            errors.append(f"{where}: id must be a string (quote it: '{aid}')")
        elif not ACTIVITY_ID.match(aid) or aid in RESERVED_IDS:
            errors.append(
                f"{where}: id must be a lowercase-alphanumeric-hyphen slug "
                f"(e.g. hr-recruitment), not {aid!r}"
                f"{' — entity is reserved for the export entity node' if aid in RESERVED_IDS else ''}"
            )
        elif aid in seen_ids:
            errors.append(f"{where}: duplicate id {aid!r}")
        else:
            seen_ids.add(aid)
        if _empty(act.get("name")):
            errors.append(f"{where}: name is mandatory")
        elif not isinstance(act.get("name"), str):
            errors.append(f"{where}: name must be a string")

        role = act.get("role")
        if not isinstance(role, str) or role not in ROLES:
            errors.append(f"{where}: role must be one of {sorted(ROLES)}")
            continue
        if not isinstance(act.get("status"), str) or act.get("status") not in STATUSES:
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

        # Free-text list fields: a string or a list of strings.
        for field in TEXT_LIST_FIELDS:
            val = act.get(field)
            if val is None or isinstance(val, str):
                continue
            if not (isinstance(val, list)
                    and all(isinstance(x, str) for x in val)):
                errors.append(
                    f"{where}: {field} must be a string or a list of strings "
                    f"(got {val!r}) — quote values YAML reads as booleans, "
                    f"numbers or dates"
                )

        # Data categories: strings or {name, special_category: art9|art10}.
        # A typo'd flag ("Art. 9", true) used to fall through silently and
        # switch the Art. 9/10 basis requirement off.
        special = []
        dcs = act.get("data_categories")
        if dcs is not None and not isinstance(dcs, list) and not _is_unknown(dcs):
            errors.append(f"{where}: data_categories must be a list")
            dcs = []
        for d_idx, dc in enumerate(dcs if isinstance(dcs, list) else []):
            if isinstance(dc, str):
                continue
            if not isinstance(dc, dict):
                errors.append(
                    f"{where}: data_categories[{d_idx}] must be a string or a "
                    f"mapping {{name, special_category}} (got {dc!r})"
                )
                continue
            extra = sorted(set(dc) - DATA_CATEGORY_KEYS)
            if extra:
                errors.append(
                    f"{where}: data_categories[{d_idx}] has unknown key(s) "
                    f"{extra} — the flag key is special_category"
                )
            if _empty(dc.get("name")) or not isinstance(dc.get("name"), str):
                errors.append(f"{where}: data_categories[{d_idx}].name must be a non-empty string")
            if "special_category" in dc:
                flag = dc["special_category"]
                if flag in SPECIAL_CATEGORIES:
                    special.append(dc.get("name", "?"))
                elif _is_unknown(flag):
                    pass
                else:
                    errors.append(
                        f"{where}: data_categories[{d_idx}].special_category "
                        f"must be art9, art10 or unknown (got {flag!r}) — omit "
                        f"the key for ordinary data"
                    )
        # Art. 30(2) carries no Art. 9(2) basis for processors: the basis is
        # the controller's to record.
        if special and role in ("controller", "joint") \
                and _empty(act.get("special_category_basis")):
            errors.append(
                f"{where}: data categories {special} are flagged art9/art10 but "
                f"special_category_basis is missing"
            )

        # Retention coherence (controller/joint only).
        retention = act.get("retention")
        if role in ("controller", "joint") and isinstance(retention, dict):
            extra = sorted(set(retention) - RETENTION_KEYS)
            if extra:
                errors.append(
                    f"{where}: retention has unknown key(s) {extra} — use "
                    f"{{limit, criteria}}"
                )
            limit, criteria = retention.get("limit"), retention.get("criteria")
            if _empty(limit) and _empty(criteria):
                errors.append(
                    f"{where}: retention needs a limit or criteria (Art. 30(1)(f))"
                )
            elif (
                isinstance(limit, str)
                and VAGUE_RETENTION.search(limit)
                and not CONCRETE_PERIOD.search(REVIEW_PERIOD.sub(" ", limit))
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

        # Review-cadence fields (voluntary; ICO documentation guidance: records
        # are kept up to date via assigned owners and a review cadence). They
        # live in the YAML only — the renderer never puts them in the
        # producible record.
        if "owner" in act and not (isinstance(act.get("owner"), str) and act["owner"].strip()):
            errors.append(f"{where}: owner must be a non-empty string")
        for dfield in ("last_reviewed", "review_due"):
            dval = act.get(dfield)
            if dval is None or _is_unknown(dval):
                continue
            if not is_iso_date(dval):
                errors.append(
                    f"{where}: {dfield} must be a real ISO date YYYY-MM-DD "
                    f"(got {dval!r}) — quote it in the YAML so it stays a string"
                )
        due = act.get("review_due")
        if is_iso_date(due) and due < datetime.date.today().isoformat():
            warnings.append(
                f"{where}: review_due {due} is in the past — the entry is "
                f"stale; re-confirm its facts with the owner"
                f"{' (' + act['owner'] + ')' if isinstance(act.get('owner'), str) else ''} "
                f"and move the date. (Counsel-side flag: not rendered into the record.)"
            )

        # dpia_ref (optional): `none`, `unknown`, or the mapping the schema
        # defines. The renderer cites file + date and import_dpia derives
        # art36 as a tri-state, so an off-schema shape here would ship a
        # blank citation or an unparseable consultation answer unnoticed.
        dref = act.get("dpia_ref")
        if dref is not None and dref != "none" and not _is_unknown(dref):
            if not isinstance(dref, dict):
                errors.append(
                    f"{where}: dpia_ref must be none, unknown, or a mapping "
                    f"{{file, date, screen, residual_summary, art36}} (got {type(dref).__name__})"
                )
            else:
                extra = sorted(set(dref) - DPIA_REF_KEYS)
                if extra:
                    errors.append(f"{where}: dpia_ref has unknown key(s) {extra}")
                if not (isinstance(dref.get("file"), str) and dref["file"].strip()):
                    errors.append(f"{where}: dpia_ref.file must be a non-empty string")
                if "date" in dref and not _is_unknown(dref["date"]) \
                        and not is_iso_date(dref["date"]):
                    errors.append(
                        f"{where}: dpia_ref.date must be a real ISO date YYYY-MM-DD "
                        f"(got {dref['date']!r}) — quote it in the YAML so it stays a string"
                    )
                for tfield in ("screen", "residual_summary"):
                    if tfield in dref and not isinstance(dref[tfield], str):
                        errors.append(f"{where}: dpia_ref.{tfield} must be a string")
                if "art36" in dref and not (
                    isinstance(dref["art36"], bool) or dref["art36"] == "conditional"
                    or _is_unknown(dref["art36"])
                ):
                    errors.append(
                        f"{where}: dpia_ref.art36 must be true, false or \"conditional\" "
                        f"(got {dref['art36']!r})"
                    )

        # DPV concept tags (optional): vocabulary-only validation against the
        # vendored snapshot. A tag outside the vendored modules, an unknown
        # concept, or a cross-family tag (a legal basis under purposes) is an
        # authoring error — but a tag is never required, and never a fact.
        concepts = act.get("concepts")
        if concepts is not None:
            if not isinstance(concepts, dict):
                errors.append(
                    f"{where}: concepts must be a mapping of register field → "
                    f"list of DPV IRIs/CURIEs"
                )
            else:
                try:
                    snap = load_dpv_snapshot()
                except RegisterInputError as exc:
                    errors.append(f"{where}: concepts present but {exc}")
                    snap = None
                for fname, vals in (concepts or {}).items() if snap else []:
                    if fname not in CONCEPT_FIELDS:
                        errors.append(
                            f"{where}: concepts.{fname} is not a taggable field "
                            f"(taggable: {', '.join(sorted(CONCEPT_FIELDS))})"
                        )
                        continue
                    if not isinstance(vals, list) or not vals:
                        errors.append(
                            f"{where}: concepts.{fname} must be a non-empty "
                            f"list of DPV IRIs/CURIEs"
                        )
                        continue
                    want = CONCEPT_FIELDS[fname]
                    for v in vals:
                        curie, err = normalize_dpv(v, snap["namespaces"])
                        if err:
                            errors.append(f"{where}: concepts.{fname}: {err}")
                            continue
                        entry = snap["concepts"].get(curie)
                        if entry is None:
                            errors.append(
                                f"{where}: concepts.{fname}: {curie!r} is not "
                                f"a DPV {snap.get('dpv_version', '?')} concept "
                                f"in the vendored modules — check the spelling "
                                f"against references/dpv/dpv-concepts.yaml"
                            )
                        elif entry.get("category") == want:
                            pass
                        elif entry.get("category") == "other":
                            warnings.append(
                                f"{where}: concepts.{fname}: {curie} "
                                f"({entry.get('label')}) is not in the DPV "
                                f"{want} family — confirm the tag fits the "
                                f"field. (Counsel-side flag: not rendered "
                                f"into the record.)"
                            )
                        else:
                            errors.append(
                                f"{where}: concepts.{fname}: {curie} "
                                f"({entry.get('label')}) is a "
                                f"{entry.get('category')} concept — the field "
                                f"takes the DPV {want} family; fix the tag or "
                                f"move it to the matching field"
                            )

        # Recipients: a {vendor: slug} entry must resolve against the registry
        # and may carry nothing but the reference (plus a note) — the registry
        # is authoritative for name and third-country status.
        resolved_recipients = []
        recipients = act.get("recipients")
        if recipients is not None and not _is_unknown(recipients) \
                and not isinstance(recipients, list):
            # A bare string iterates character by character, so a
            # third-country recipient could never be flagged.
            errors.append(f"{where}: recipients must be a list")
            recipients = []
        for r_idx, r in enumerate(recipients if isinstance(recipients, list) else []):
            if isinstance(r, dict) and "vendor" in r:
                if not isinstance(r.get("vendor"), str):
                    errors.append(
                        f"{where}: recipients[{r_idx}] vendor reference must be "
                        f"a slug string"
                    )
                    continue
                extra_keys = set(r) - VENDOR_REF_KEYS
                if extra_keys:
                    errors.append(
                        f"{where}: recipients[{r_idx}] vendor reference must not "
                        f"carry {sorted(extra_keys)} — set those once in "
                        f"vendors.{r.get('vendor')}"
                    )
                if r.get("vendor") not in vendors:
                    errors.append(
                        f"{where}: recipients[{r_idx}] references vendor "
                        f"{r.get('vendor')!r} which is not in the vendors registry"
                    )
                    continue
            elif not isinstance(r, (str, dict)):
                errors.append(
                    f"{where}: recipients[{r_idx}] must be a name string, a "
                    f"{{name, third_country}} mapping or a {{vendor: slug}} "
                    f"reference (got {r!r})")
            elif isinstance(r, dict) and not (
                    isinstance(r.get("name"), str) and r["name"].strip()):
                errors.append(
                    f"{where}: recipients[{r_idx}].name must be a non-empty string")
            if isinstance(r, dict) and "vendor" not in r and "third_country" in r:
                tc = r["third_country"]
                if not (tc is True or tc is False or _is_unknown(tc)):
                    # The coherence gate fires on `is True`: a "yes" string
                    # would switch it off silently.
                    errors.append(
                        f"{where}: recipients[{r_idx}].third_country must be "
                        f"true, false or 'unknown' (got {tc!r})"
                    )
            resolved = resolve_recipient(r, vendors)
            if resolved is not None:
                resolved_recipients.append(resolved)

        # Transfer coherence: any third-country recipient needs a transfer entry.
        third_country = [
            r.get("name", "?")
            for r in resolved_recipients
            if isinstance(r, dict) and r.get("third_country") is True
        ]
        # Each third-country recipient's accepted link tokens: its name, and
        # its vendor slug when it is a registry reference.
        tc_tokens = []
        for raw in recipients if isinstance(recipients, list) else []:
            res = resolve_recipient(raw, vendors)
            if isinstance(res, dict) and res.get("third_country") is True:
                toks = {res.get("name")} if isinstance(res.get("name"), str) else set()
                if isinstance(raw, dict) and isinstance(raw.get("vendor"), str):
                    toks.add(raw["vendor"])
                    ent = vendors.get(raw["vendor"])
                    if isinstance(ent, dict) and isinstance(ent.get("name"), str):
                        toks.add(ent["name"])
                tc_tokens.append((res.get("name", "?"), toks))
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
                            f"(DEROGATION one of {', '.join(ART49_DEROGATIONS)}) "
                            f"— or a non-empty list of these for multi-jurisdiction "
                            f"safeguards (e.g. [sccs, uk-addendum])"
                        )
                    elif m in UK_ONLY_MECHANISMS and "uk-gdpr" not in juris:
                        warnings.append(
                            f"{where}: transfers[{t_idx}] uses {m}, a UK GDPR "
                            f"instrument, but uk-gdpr is not a declared "
                            f"jurisdiction — declare uk-gdpr or use the EU "
                            f"instrument. (Counsel-side flag: not rendered into "
                            f"the record.)"
                        )
                    elif m.startswith("art49-"):
                        if m == "art49-legitimate-interests" \
                                and _empty(transfer.get("docs")):
                            # Art. 30(1)(e) / 30(2)(c): for this route the
                            # record must document the suitable safeguards.
                            errors.append(
                                f"{where}: transfers[{t_idx}] relies on the Art. 49(1) "
                                f"second-subparagraph route (art49-legitimate-interests) — "
                                f"Art. 30(1)(e)/(2)(c) require documentation of the "
                                f"suitable safeguards: set docs (or docs: unknown)"
                            )
                        warnings.append(
                            f"{where}: transfers[{t_idx}] to {transfer.get('destination')!r} relies on "
                            f"an Art. 49 derogation ({m}). Per EDPB Guidelines 2/2018 derogations are "
                            f"interpreted restrictively (the Recital 111 'occasional' limit binds the "
                            f"contract and legal-claims derogations), and a transfer occurring "
                            f"regularly within a stable relationship is systematic, not occasional — "
                            f"frame it on an Art. 45/46 mechanism instead. "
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
                elif rcp is not None:
                    # The link must land: a typo'd name would render a
                    # "covers: …" line pointing at nothing.
                    known = set()
                    for raw in recipients if isinstance(recipients, list) else []:
                        if isinstance(raw, str):
                            known.add(raw)
                        elif isinstance(raw, dict):
                            if isinstance(raw.get("name"), str):
                                known.add(raw["name"])
                            if isinstance(raw.get("vendor"), str):
                                known.add(raw["vendor"])
                    for res in resolved_recipients:
                        if isinstance(res, dict) and isinstance(res.get("name"), str):
                            known.add(res["name"])
                    for x in (rcp if isinstance(rcp, list) else [rcp]):
                        if x not in known:
                            errors.append(
                                f"{where}: transfers[{t_idx}].recipient {x!r} names "
                                f"no recipients[] entry of this activity (by name "
                                f"or vendor slug) — fix the link or the list"
                            )
        # Per-recipient coverage: when every transfer names the recipient(s)
        # it covers, a third-country recipient no transfer names is an
        # unrecorded transfer. An unlinked transfer still covers everything
        # (the link is optional), so registers without links are unaffected.
        if has_transfers and tc_tokens and all(
            isinstance(t, dict) and t.get("recipient") is not None for t in transfers
        ):
            linked = set()
            for t in transfers:
                rcp = t.get("recipient")
                for x in rcp if isinstance(rcp, list) else [rcp]:
                    if isinstance(x, str):
                        linked.add(x)
            uncovered = [name for name, toks in tc_tokens if not (toks & linked)]
            if uncovered:
                contradictions.append(
                    f"{where}: recipients {uncovered} are flagged third_country "
                    f"but no transfers entry covers them (every transfer names "
                    f"its recipient, none names these) — add a transfers entry "
                    f"per destination (mechanism: unknown if not yet confirmed)"
                )
        # Mirror of the third-country coherence gate, counsel-side: a transfer
        # entry with no recipient flagged third_country: true usually means a
        # recipient flag was missed (EDPB 05/2021: remote access and
        # third-country cloud storage count) — or the transfer is stale.
        if has_transfers and not third_country:
            warnings.append(
                f"{where}: transfers are recorded but no recipient is flagged "
                f"third_country: true — confirm the recipient flags (unknown "
                f"flags count as unconfirmed) or remove the stale transfer "
                f"entry. (Counsel-side flag: not rendered into the record.)"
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
