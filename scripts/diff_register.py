#!/usr/bin/env python3
"""diff_register.py — schema-aware diff of two register versions (ropa-builder).

Usage:
    python3 diff_register.py OLD.yaml NEW.yaml [--json] [--exit-code]

Answers "what changed since the last rendered record?" in the register's own
vocabulary: entity fields, jurisdictions, vendors, and activities (added /
removed / changed, with field-level old → new pairs on leaf paths). Git shows
text lines; this shows register facts — use it for the Add/Update delivery
summary and for audit-friendly change notes.

Exit codes:
    0  ran (identical or different — see output)
    1  input error (missing file, bad YAML, not a mapping, oversized)
    4  differences found, only when --exit-code is passed (for scripted use;
       distinct from the validator's 1/3 so callers cannot confuse a diff
       with a validation failure)
"""

import argparse
import json
import os
import sys
from pathlib import Path

try:
    import yaml
except ImportError:  # pragma: no cover
    print("Error: PyYAML is required (pip install pyyaml)", file=sys.stderr)
    sys.exit(1)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_register import (  # noqa: E402
    RegisterInputError, load_capped_yaml,
)


def _fail(msg):
    print(f"diff_register: {msg}", file=sys.stderr)
    sys.exit(1)


def _load(path):
    try:
        reg = load_capped_yaml(path, path)
    except RegisterInputError as exc:
        _fail(str(exc))
    if not isinstance(reg, dict):
        _fail(f"{path}: register root must be a mapping")
    return reg


class _Absent:
    """Marks a side where the key does not exist — distinct from a YAML null."""

    def __repr__(self):
        return "absent"


ABSENT = _Absent()


def _item_key(item):
    """Identity of a list item, or None when it has none: a string is its own
    key; a mapping is keyed by what names it in the register vocabulary
    (transfers by destination + recipient link, recipients by vendor slug or
    name, data categories by name)."""
    if isinstance(item, str):
        return item
    if not isinstance(item, dict):
        return None
    if "destination" in item:
        rcp = item.get("recipient")
        rcp = ",".join(map(str, rcp)) if isinstance(rcp, list) else rcp
        return f"{item.get('destination')}" + (f" -> {rcp}" if rcp else "")
    for k in ("id", "vendor", "name"):
        if isinstance(item.get(k), str):
            return item[k]
    return None


def _keyed(items):
    """{key: item} when every item has a distinct key, else None."""
    out = {}
    for x in items:
        k = _item_key(x)
        if k is None or k in out:
            return None
        out[k] = x
    return out


def _leaf_diffs(old, new, path=""):
    """Yield (path, old_value, new_value) for changed leaves; ABSENT marks a
    missing side. Scalar lists compare as whole values. Lists of mappings
    match items by identity (name, vendor slug, destination) so an insertion
    or reordering is not misreported as every later item changing; they fall
    back to position only when items cannot be keyed."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new), key=str):
            sub = f"{path}.{key}" if path else str(key)
            if key not in old:
                yield (sub, ABSENT, new[key])
            elif key not in new:
                yield (sub, old[key], ABSENT)
            else:
                yield from _leaf_diffs(old[key], new[key], sub)
    elif isinstance(old, list) and isinstance(new, list) and (
        any(isinstance(x, (dict, list)) for x in old + new)
    ):
        ko, kn = _keyed(old), _keyed(new)
        if ko is not None and kn is not None:
            for k in [k for k in ko if k not in kn]:
                yield (f"{path}[{k}]", ko[k], ABSENT)
            for k in kn:
                sub = f"{path}[{k}]"
                if k not in ko:
                    yield (sub, ABSENT, kn[k])
                else:
                    yield from _leaf_diffs(ko[k], kn[k], sub)
            return
        for i in range(max(len(old), len(new))):
            sub = f"{path}[{i}]"
            if i >= len(old):
                yield (sub, ABSENT, new[i])
            elif i >= len(new):
                yield (sub, old[i], ABSENT)
            else:
                yield from _leaf_diffs(old[i], new[i], sub)
    elif old != new or type(old) is not type(new):
        yield (path, old, new)


def _entry(p, o, n):
    """JSON-friendly change record: an absent side is omitted (null means
    the register holds an explicit null)."""
    e = {"field": p}
    if o is not ABSENT:
        e["old"] = o
    if n is not ABSENT:
        e["new"] = n
    return e


KNOWN_TOP = {"entity", "jurisdictions", "vendors", "activities"}


def diff(old, new):
    report = {"entity": [], "jurisdictions": [], "vendors": [], "other": [],
              "activities": {"added": [], "removed": [], "changed": {},
                             "unkeyed": []}}

    for p, o, n in _leaf_diffs(old.get("entity") or {}, new.get("entity") or {}):
        report["entity"].append(_entry(p, o, n))

    oj = old.get("jurisdictions", ["eu-gdpr"])
    nj = new.get("jurisdictions", ["eu-gdpr"])
    if oj != nj:
        report["jurisdictions"].append({"old": oj, "new": nj})

    for p, o, n in _leaf_diffs(old.get("vendors") or {}, new.get("vendors") or {}):
        report["vendors"].append(_entry(p, o, n))

    # Every other top-level key (schema_version, …) is a fact too.
    o_rest = {k: v for k, v in old.items() if k not in KNOWN_TOP}
    n_rest = {k: v for k, v in new.items() if k not in KNOWN_TOP}
    for p, o, n in _leaf_diffs(o_rest, n_rest):
        report["other"].append(_entry(p, o, n))

    def by_id(reg, side):
        acts = reg.get("activities")
        if not isinstance(acts, list):
            if acts is not None:
                report["activities"]["unkeyed"].append(
                    f"{side}: activities is not a list ({type(acts).__name__})")
            return {}
        out = {}
        for i, a in enumerate(acts):
            aid = a.get("id") if isinstance(a, dict) else None
            if not isinstance(aid, str):
                # Never silently dropped: an activity without a usable id
                # cannot be compared, so say so.
                report["activities"]["unkeyed"].append(
                    f"{side}: activities[{i}] has no string id ({aid!r}) — not compared")
            elif aid in out:
                report["activities"]["unkeyed"].append(
                    f"{side}: duplicate activity id {aid!r} (activities[{i}]) — "
                    f"only the first is compared")
            else:
                out[aid] = a
        return out

    old_acts, new_acts = by_id(old, "old"), by_id(new, "new")
    report["activities"]["added"] = sorted(set(new_acts) - set(old_acts), key=str)
    report["activities"]["removed"] = sorted(set(old_acts) - set(new_acts), key=str)
    for aid in sorted(set(old_acts) & set(new_acts), key=str):
        changes = [_entry(p, o, n)
                   for p, o, n in _leaf_diffs(old_acts[aid], new_acts[aid])]
        if changes:
            report["activities"]["changed"][aid] = changes
    return report


def _short(c, side):
    if side not in c:
        return "absent"
    value = c[side]
    text = "null" if value is None else str(value)
    return text if len(text) <= 80 else text[:77] + "..."


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("old")
    ap.add_argument("new")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    ap.add_argument("--exit-code", action="store_true",
                    help="exit 4 when differences are found")
    args = ap.parse_args()

    report = diff(_load(args.old), _load(args.new))
    different = bool(
        report["entity"] or report["jurisdictions"] or report["vendors"]
        or report["other"]
        or report["activities"]["added"] or report["activities"]["removed"]
        or report["activities"]["changed"] or report["activities"]["unkeyed"]
    )

    if args.json:
        print(json.dumps(report, indent=2, default=str))
    elif not different:
        print("no differences — the registers record the same facts")
    else:
        for c in report["entity"]:
            print(f"entity: {c['field']}: {_short(c, 'old')} -> {_short(c, 'new')}")
        for c in report["jurisdictions"]:
            print(f"jurisdictions: {c['old']} -> {c['new']}")
        for c in report["vendors"]:
            print(f"vendors: {c['field']}: {_short(c, 'old')} -> {_short(c, 'new')}")
        for c in report["other"]:
            print(f"{c['field']}: {_short(c, 'old')} -> {_short(c, 'new')}")
        for msg in report["activities"]["unkeyed"]:
            print(f"activity not compared: {msg}")
        for aid in report["activities"]["added"]:
            print(f"activity added: {aid}")
        for aid in report["activities"]["removed"]:
            print(f"activity removed: {aid}")
        for aid, changes in report["activities"]["changed"].items():
            for c in changes:
                print(f"activity {aid}: {c['field']}: "
                      f"{_short(c, 'old')} -> {_short(c, 'new')}")

    sys.exit(4 if (different and args.exit_code) else 0)


if __name__ == "__main__":
    main()
