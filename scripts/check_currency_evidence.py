#!/usr/bin/env python3
"""check_currency_evidence.py — re-check the committed evidence of each currency pass.

A currency pass commits a ledger (references/currency-ledger/<date>.jsonl): one row
per legal claim, with the URLs read and the words quoted from them. This script
re-checks those rows against the fetch results the pass saved, so a reviewer or CI
can confirm a ledger without repeating the fetches.

  check_currency_evidence.py [<repo-root>]
      For every ledger with an evidence folder (<date>.fetched/ beside it):
        - every file in the folder still has the checksum recorded for it;
        - every URL on a sourced row has a saved fetch;
        - every quoted passage is found in the page text of a save for that row;
        - a VERIFIED or WORDING row cites at least one official host.
      A ledger without an evidence folder fails unless its file name is listed in
      references/currency-ledger/NO-EVIDENCE (passes that predate this check).
      Exit 0 clean, 1 on any failure.

  check_currency_evidence.py --import <fetched-dir> <date> [<repo-root>]
      Copy a pass's saved fetches into references/currency-ledger/<date>.fetched/.
      Saves from official hosts are copied whole. A save from any other host is
      recorded by URL and checksum only (its text is the publisher's), so a row
      that rests only on such saves is reported as not re-checkable here.

The commit gate of the legal-currency-pass skill stays the authority on whether a
pass may be committed; this script only makes its evidence re-checkable afterwards.
Pure stdlib.
"""
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import urlparse

SOURCED = {"VERIFIED", "CORROBORATED", "CHANGED", "WORDING"}
NEEDS_OFFICIAL = {"VERIFIED", "WORDING"}
# Hosts whose saved text is committed whole: legislation portals, gazettes,
# regulators and courts on a government or institutional suffix.
OFFICIAL = re.compile(
    r"(^|\.)(gov|mil|int|gov\.[a-z]{2}|gob\.[a-z]{2}|go\.[a-z]{2}|gouv\.[a-z]{2}|"
    r"gouv\.qc\.ca|gc\.ca|europa\.eu|admin\.ch|parliament\.uk|ico\.org\.uk|cnil\.fr)$")
WRAP = re.compile(r"<fetched-web-content>\n?(.*?)(?:</fetched-web-content>|\Z)", re.S)
CUT = re.compile(r"\[The verbatim page text stops here[^\]]*\]")
LEDGER_DIR = Path("references") / "currency-ledger"
EXEMPT_LIST = "NO-EVIDENCE"


def host(url):
    p = urlparse(url if isinstance(url, str) else "")
    if p.scheme not in ("http", "https"):
        return ""
    h = (p.hostname or "").lower()
    return h[4:] if h.startswith("www.") else h


def nurl(url):
    p = urlparse(url.strip())
    return host(url) + p.path.rstrip("/") + ("?" + p.query if p.query else "")


def norm(text):
    text = text.casefold().translate({0x2018: "'", 0x2019: "'", 0x201c: '"',
                                      0x201d: '"', 0x2013: "-", 0x2014: "-",
                                      0xa0: " "})
    return re.sub(r"\s+", " ", re.sub(r"[*_`#>|]", "", text)).strip()


def usable(body):
    """The part of a save a quote may come from, and whether it is page text."""
    m = WRAP.search(body)
    if not m:
        return body, False            # the fetch tool's own summary of the page
    k = CUT.search(m.group(1))
    return (m.group(1)[:k.start()] if k else m.group(1)), True


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read_jsonl(path):
    return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()
            if l.strip()]


def import_saves(fetched, date, root):
    fetched = Path(fetched)
    if not re.fullmatch(r"\d{4}-\d\d-\d\d", date):
        sys.exit("the date is written YYYY-MM-DD")
    dest = root / LEDGER_DIR / (date + ".fetched")
    if dest.exists():
        sys.exit(f"{dest} exists: the evidence of a pass is a record and is not replaced")
    captured = {}
    if (fetched / "manifest.jsonl").is_file():
        captured = {m["file"]: m.get("sha256") for m in read_jsonl(fetched / "manifest.jsonl")}
    dest.mkdir(parents=True)
    index, kept = [], 0
    for f in sorted(fetched.glob("*.txt")):
        raw = f.read_bytes()
        first = raw.decode("utf-8", errors="replace").partition("\n")[0]
        if not first.startswith("URL:"):
            continue
        url = first[4:].strip()
        whole = bool(OFFICIAL.search(host(url)))
        if whole:
            shutil.copyfile(f, dest / f.name)
            kept += 1
        index.append({"file": f.name, "url": url, "sha256": sha(raw),
                      "captured": f.name in captured, "withheld": not whole})
    if captured:
        shutil.copyfile(fetched / "manifest.jsonl", dest / "manifest.jsonl")
    with open(dest / "index.jsonl", "w", encoding="utf-8") as out:
        for row in index:
            out.write(json.dumps(row, ensure_ascii=False) + "\n")
    print(f"{dest.relative_to(root)}: {len(index)} saves indexed, {kept} copied whole, "
          f"{len(index) - kept} recorded by checksum only")


def check_ledger(ledger_path, errs):
    """Returns (sourced rows, rows re-checked, rows not re-checkable, rows on a tool summary)."""
    name = ledger_path.name
    folder = ledger_path.with_name(ledger_path.stem + ".fetched")
    try:
        index = read_jsonl(folder / "index.jsonl")
    except (OSError, ValueError) as e:
        errs.append(f"{name}: evidence index could not be read ({e})")
        return 0, 0, 0, 0
    manifest = {}
    if (folder / "manifest.jsonl").is_file():
        manifest = {m["file"]: m.get("sha256") for m in read_jsonl(folder / "manifest.jsonl")}
    saves = {}                        # normalised url -> [(usable text | None, is page text)]
    listed = set()
    for row in index:
        fn, url = row.get("file", ""), row.get("url", "")
        listed.add(fn)
        path = folder / fn
        if row.get("captured") and manifest.get(fn) != row.get("sha256"):
            errs.append(f"{name}: {fn} is marked as captured by the hook but its checksum "
                        "is not the one the hook recorded")
        if not path.is_file():
            if not row.get("withheld"):
                errs.append(f"{name}: {fn} is indexed as kept but is missing")
            saves.setdefault(nurl(url), []).append((None, False))
            continue
        raw = path.read_bytes()
        if sha(raw) != row.get("sha256"):
            errs.append(f"{name}: {fn} was changed after the pass saved it")
        first, _, body = raw.decode("utf-8", errors="replace").partition("\n")
        if nurl(first[4:]) != nurl(url):
            errs.append(f"{name}: {fn} does not hold the URL the index gives for it")
        text, page = usable(body)
        saves.setdefault(nurl(url), []).append((norm(text), page))
    for path in sorted(folder.glob("*.txt")):
        if path.name not in listed:
            errs.append(f"{name}: {path.name} is in the evidence folder but not in its index")
    sourced = checked = blind = summary = 0
    for n, row in enumerate(read_jsonl(ledger_path), 1):
        outcome = row.get("outcome")
        if outcome not in SOURCED:
            continue
        sourced += 1
        where = f"{name} row {n} ({row.get('file')}:{row.get('line')})"
        urls = row.get("urls") or []
        if outcome in NEEDS_OFFICIAL and not any(OFFICIAL.search(host(u)) for u in urls):
            errs.append(f"{where}: {outcome} cites no official host")
        got = []
        for u in dict.fromkeys(nurl(u) for u in urls):
            if u not in saves:
                errs.append(f"{where}: no saved fetch for {u}")
            got += saves.get(u, [])
        parts = [p for p in (norm(x) for x in re.split(r"\s*(?:…|\.\.\.)\s*", row.get("quote") or ""))
                 if len(p) >= 4]
        if not parts:
            errs.append(f"{where}: {outcome} row carries no quote")
            continue
        lost = [p for p in parts if not any(t is not None and p in t for t, _ in got)]
        if not lost:
            checked += 1
            if not any(page for t, page in got if t is not None and any(p in t for p in parts)):
                summary += 1
        elif any(t is None for t, _ in got):
            blind += 1                # the missing words may sit in a save kept by checksum only
        else:
            errs.append(f"{where}: quoted words not found in its saves: {lost[0][:70]!r}")
    return sourced, checked, blind, summary


def main():
    args = sys.argv[1:]
    if args and args[0] in ("-h", "--help"):
        sys.exit(__doc__)
    if args and args[0] == "--import":
        if len(args) not in (3, 4):
            sys.exit(__doc__)
        import_saves(args[1], args[2], Path(args[3]) if len(args) == 4 else Path.cwd())
        return
    root = Path(args[0]) if args else Path(__file__).resolve().parent.parent
    ldir = root / LEDGER_DIR
    exempt = set()
    if (ldir / EXEMPT_LIST).is_file():
        exempt = {l.strip() for l in (ldir / EXEMPT_LIST).read_text(encoding="utf-8").splitlines()
                  if l.strip() and not l.startswith("#")}
    errs = []
    for ledger in sorted(ldir.glob("*.jsonl")):
        if not ledger.with_name(ledger.stem + ".fetched").is_dir():
            if ledger.name in exempt:
                print(f"{ledger.name}: no evidence committed (listed in {EXEMPT_LIST})")
            else:
                errs.append(f"{ledger.name}: no evidence folder {ledger.stem}.fetched/ and "
                            f"not listed in {EXEMPT_LIST}")
            continue
        if ledger.name in exempt:
            errs.append(f"{ledger.name}: has an evidence folder, so it does not belong in {EXEMPT_LIST}")
        s, c, b, t = check_ledger(ledger, errs)
        print(f"{ledger.name}: {s} sourced rows | {c} re-checked against saved fetches "
              f"({t} on a fetch-tool summary, not page text) | {b} not re-checkable "
              "(save kept by checksum only)")
    for e in errs:
        print("FAIL  " + e)
    sys.exit(1 if errs else 0)


if __name__ == "__main__":
    main()
