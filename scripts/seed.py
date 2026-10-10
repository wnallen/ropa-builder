#!/usr/bin/env python3
"""seed.py — instantiate activity and vendor seeds into a register (ropa-builder).

Usage:
    python3 seed.py --list                      # one line per seed and vendor seed
    python3 seed.py --seeds a,b [--vendors x,y] --out NEW.yaml
                    [--into REGISTER.yaml]      # add to an existing register (new copy)
                    [--entity-name X --entity-contact X]
                    [--jurisdictions eu-gdpr,uk-gdpr] [--json]

Why a script: the seed library is ~8k tokens and the vendor library ~2k. An
agent that reads both files to copy out two seeds pays for all of them on
every Init-from-seeds run. `--list` costs a few hundred tokens; instantiation
emits nothing the agent has to read back except the validator's report.

Honesty rules (regression-pinned in the libraries, preserved here verbatim):
every instantiated seed keeps `provenance: assumed`; entity-specific leaves
(`toms`, most retention limits, every vendor `third_country`) stay the explicit
value `unknown` until the user confirms them; seed values are another
organisation's published facts — defaults to confirm, never facts about the
user's processing. Read `references/seed-library/seed-catalog.md` and
`references/vendor-library/vendor-catalog.md` for the per-seed caveats before
presenting the result, and name every seed used in the delivery summary.

Exit codes:
    0  written (register validated; unknowns are gaps, not errors)
    1  input error (unknown seed id, duplicate activity id in the target,
       --out equal to --into, unwritable path, validation error)
    3  the instantiated register fails coherence validation (nothing written)

Never mutates an existing register in place: --out must differ from --into.
"""

import argparse
import copy
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_register import (  # noqa: E402
    RegisterInputError, load_capped_yaml, write_validated_register,
)

ROOT = Path(__file__).resolve().parent.parent
SEEDS_PATH = ROOT / "references" / "seed-library" / "seeds.yaml"
VENDORS_PATH = ROOT / "references" / "vendor-library" / "vendors.yaml"


def _fail(code, msg):
    print(f"seed: {msg}", file=sys.stderr)
    sys.exit(code)


def load_libraries():
    try:
        seeds = load_capped_yaml(SEEDS_PATH, "seed library")
        vendors = load_capped_yaml(VENDORS_PATH, "vendor library")
    except RegisterInputError as exc:
        _fail(1, str(exc))
    seed_map = {s["seed_id"]: s for s in seeds.get("seeds", [])
                if isinstance(s, dict) and isinstance(s.get("seed_id"), str)}
    vendor_map = {v["vendor_slug"]: v for v in vendors.get("vendors", [])
                  if isinstance(v, dict) and isinstance(v.get("vendor_slug"), str)}
    return seed_map, vendor_map


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--list", action="store_true", help="list seed and vendor ids")
    ap.add_argument("--seeds", default="", help="comma-separated seed ids")
    ap.add_argument("--vendors", default="", help="comma-separated vendor slugs")
    ap.add_argument("--out", help="path for the resulting register YAML")
    ap.add_argument("--into", help="existing register to add the seeds to")
    ap.add_argument("--entity-name")
    ap.add_argument("--entity-contact")
    ap.add_argument("--jurisdictions",
                    help="comma-separated regime codes (default eu-gdpr; new "
                         "registers only)")
    ap.add_argument("--json", action="store_true", help="machine-readable report")
    args = ap.parse_args()

    seed_map, vendor_map = load_libraries()

    if args.list:
        for sid, s in seed_map.items():
            act = s.get("activity", {})
            print(f"seed    {sid:28} {act.get('role', '?'):10} {act.get('name', '')}")
        for slug, v in vendor_map.items():
            print(f"vendor  {slug:28} {v.get('entry', {}).get('name', '')}")
        sys.exit(0)

    wanted_seeds = [x.strip() for x in args.seeds.split(",") if x.strip()]
    wanted_vendors = [x.strip() for x in args.vendors.split(",") if x.strip()]
    if not wanted_seeds and not wanted_vendors:
        _fail(1, "nothing to instantiate — pass --seeds and/or --vendors (or --list)")
    if not args.out:
        _fail(1, "--out is required")
    if wanted_vendors and not wanted_seeds and not args.into:
        # A vendors-only new register has no activities, which never validates.
        _fail(1, "--vendors alone needs --into (add vendors to an existing "
                 "register) or --seeds (activities to reference them)")
    if args.into:
        ignored = [f for f, v in (("--entity-name", args.entity_name),
                                  ("--entity-contact", args.entity_contact),
                                  ("--jurisdictions", args.jurisdictions)) if v]
        if ignored:
            _fail(1, f"{', '.join(ignored)} only apply to a new register — with "
                     f"--into, edit the existing register's entity/jurisdictions "
                     f"instead")
    unknown = [s for s in wanted_seeds if s not in seed_map]
    if unknown:
        _fail(1, f"unknown seed id(s) {unknown} — run --list")
    unknown = [v for v in wanted_vendors if v not in vendor_map]
    if unknown:
        _fail(1, f"unknown vendor slug(s) {unknown} — run --list")

    out_path = Path(args.out)
    if args.into and out_path.resolve() == Path(args.into).resolve():
        _fail(1, "--out must differ from --into — never mutate the user's "
                 "register in place (write a new copy)")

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
            "jurisdictions": [c.strip() for c in (args.jurisdictions or "eu-gdpr").split(",")
                              if c.strip()],
            "entity": {
                "name": args.entity_name or "unknown",
                "contact": args.entity_contact or "unknown",
                "representative": "unknown",
                "dpo": "unknown",
            },
            "activities": [],
        }

    # String ids only: a malformed id (a list) is unhashable; the validation
    # of the written result reports it.
    existing_ids = {a.get("id") for a in reg["activities"]
                    if isinstance(a, dict) and isinstance(a.get("id"), str)}
    added = []
    for sid in wanted_seeds:
        act = copy.deepcopy(seed_map[sid]["activity"])
        if act.get("id") in existing_ids:
            _fail(1, f"seed {sid!r} instantiates activity id {act.get('id')!r}, which "
                     f"the register already has — edit the existing entry instead")
        existing_ids.add(act.get("id"))
        reg["activities"].append(act)
        added.append(act.get("id"))

    vendors_added = []
    if wanted_vendors:
        registry = reg.get("vendors")
        if registry is None:
            registry = {}
        if not isinstance(registry, dict):
            _fail(1, "--into register's vendors: block is not a mapping")
        for slug in wanted_vendors:
            if slug in registry:
                _fail(1, f"vendor {slug!r} is already in the register's vendors: registry")
            registry[slug] = copy.deepcopy(vendor_map[slug]["entry"])
            vendors_added.append(slug)
        # Keep the registry ahead of the activities that reference it.
        if "vendors" not in reg:
            items = list(reg.items())
            idx = next((i for i, (k, _) in enumerate(items) if k == "activities"), len(items))
            items.insert(idx, ("vendors", registry))
            reg = dict(items)
        else:
            reg["vendors"] = registry

    try:
        errors, contradictions, gaps, warnings, written = \
            write_validated_register(out_path, reg)
    except RegisterInputError as exc:
        _fail(1, str(exc))
    report = {"seeds": added, "vendors": vendors_added, "gaps": len(gaps),
              "errors": errors, "contradictions": contradictions,
              "warnings": warnings, "wrote": str(out_path) if written else None}
    if args.json:
        print(json.dumps(report, indent=2, default=str))
    if errors or contradictions:
        for e in errors:
            print(f"ERROR: {e}", file=sys.stderr)
        for c in contradictions:
            print(f"CONTRADICTION: {c}", file=sys.stderr)
        print("seed: nothing was written", file=sys.stderr)
        sys.exit(1 if errors else 3)
    if not args.json:
        print(f"instantiated {len(added)} seed(s) [{', '.join(added)}] and "
              f"{len(vendors_added)} vendor seed(s) [{', '.join(vendors_added)}] -> {out_path}")
        print(f"open gaps: {len(gaps)} (seed leaves left 'unknown' to confirm; "
              f"every entry keeps provenance: assumed)")
        for w in warnings:
            print(f"WARNING (counsel-side): {w}", file=sys.stderr)
    sys.exit(0)


if __name__ == "__main__":
    main()
