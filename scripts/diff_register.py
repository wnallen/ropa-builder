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
from validate_register import MAX_REGISTER_BYTES  # noqa: E402


def _fail(msg):
    print(f"diff_register: {msg}", file=sys.stderr)
    sys.exit(1)


def _load(path):
    try:
        if os.path.getsize(path) > MAX_REGISTER_BYTES:
            _fail(f"{path} exceeds {MAX_REGISTER_BYTES} bytes — refusing to parse")
        reg = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        _fail(f"file not found: {path}")
    except OSError as exc:
        _fail(f"cannot read {path}: {exc}")
    except yaml.YAMLError as exc:
        _fail(f"YAML parse error in {path}: {exc}")
    if not isinstance(reg, dict):
        _fail(f"{path}: register root must be a mapping")
    return reg


def _leaf_diffs(old, new, path=""):
    """Yield (path, old_value, new_value) for changed leaves; None marks
    an absent side. Lists compare as whole values when their items are
    scalars, element-wise otherwise."""
    if isinstance(old, dict) and isinstance(new, dict):
        for key in sorted(set(old) | set(new), key=str):
            sub = f"{path}.{key}" if path else str(key)
            if key not in old:
                yield (sub, None, new[key])
            elif key not in new:
                yield (sub, old[key], None)
            else:
                yield from _leaf_diffs(old[key], new[key], sub)
    elif isinstance(old, list) and isinstance(new, list) and (
        any(isinstance(x, (dict, list)) for x in old + new)
    ):
        for i in range(max(len(old), len(new))):
            sub = f"{path}[{i}]"
            if i >= len(old):
                yield (sub, None, new[i])
            elif i >= len(new):
                yield (sub, old[i], None)
            else:
                yield from _leaf_diffs(old[i], new[i], sub)
    elif old != new:
        yield (path, old, new)


def diff(old, new):
    report = {"entity": [], "jurisdictions": [], "vendors": [],
              "activities": {"added": [], "removed": [], "changed": {}}}

    for p, o, n in _leaf_diffs(old.get("entity") or {}, new.get("entity") or {}):
        report["entity"].append({"field": p, "old": o, "new": n})

    oj = old.get("jurisdictions", ["eu-gdpr"])
    nj = new.get("jurisdictions", ["eu-gdpr"])
    if oj != nj:
        report["jurisdictions"].append({"old": oj, "new": nj})

    for p, o, n in _leaf_diffs(old.get("vendors") or {}, new.get("vendors") or {}):
        report["vendors"].append({"field": p, "old": o, "new": n})

    def by_id(reg):
        return {a.get("id"): a for a in reg.get("activities") or []
                if isinstance(a, dict) and a.get("id")}

    old_acts, new_acts = by_id(old), by_id(new)
    report["activities"]["added"] = sorted(set(new_acts) - set(old_acts), key=str)
    report["activities"]["removed"] = sorted(set(old_acts) - set(new_acts), key=str)
    for aid in sorted(set(old_acts) & set(new_acts), key=str):
        changes = [{"field": p, "old": o, "new": n}
                   for p, o, n in _leaf_diffs(old_acts[aid], new_acts[aid])]
        if changes:
            report["activities"]["changed"][aid] = changes
    return report


def _short(value):
    text = "absent" if value is None else str(value)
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
        or report["activities"]["added"] or report["activities"]["removed"]
        or report["activities"]["changed"]
    )

    if args.json:
        print(json.dumps(report, indent=2, default=str))
    elif not different:
        print("no differences — the registers record the same facts")
    else:
        for c in report["entity"]:
            print(f"entity: {c['field']}: {_short(c['old'])} -> {_short(c['new'])}")
        for c in report["jurisdictions"]:
            print(f"jurisdictions: {c['old']} -> {c['new']}")
        for c in report["vendors"]:
            print(f"vendors: {c['field']}: {_short(c['old'])} -> {_short(c['new'])}")
        for aid in report["activities"]["added"]:
            print(f"activity added: {aid}")
        for aid in report["activities"]["removed"]:
            print(f"activity removed: {aid}")
        for aid, changes in report["activities"]["changed"].items():
            for c in changes:
                print(f"activity {aid}: {c['field']}: "
                      f"{_short(c['old'])} -> {_short(c['new'])}")

    sys.exit(4 if (different and args.exit_code) else 0)


if __name__ == "__main__":
    main()
