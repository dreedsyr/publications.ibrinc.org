#!/usr/bin/env python3
"""Build the IBR publications feed.

Pulls works from OpenAlex (by institution ID, plus an optional ORCID list),
applies the control sheet (hide list, overrides, manual additions), tags each
paper by keyword, and writes:

  docs/data/publications.json   what the web page displays
  catalog/catalog.csv           every record considered, with its status

Environment variables (all optional):
  OPENALEX_API_KEY   free key from https://openalex.org/settings/api
  CONTROL_SHEET_ID   ID of the Google Sheet (shared "anyone with the link: viewer")

Local testing:
  python scripts/build.py --fixture tests/fixture.json --sheet sheet/control.xlsx
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import html
import io
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://api.openalex.org/works"
SELECT = ",".join([
    "id", "doi", "display_name", "publication_year", "publication_date", "type",
    "authorships", "primary_location", "biblio", "abstract_inverted_index",
    "topics", "keywords", "funders",
])
SHEET_TABS = ("orcids", "hide", "overrides", "manual")


# ----------------------------------------------------------------- helpers

def log(msg: str) -> None:
    print(msg, flush=True)


def norm_work_id(value) -> str:
    """Reduce a work reference to a comparable key: 'W123...' or 'doi:10.x/y'."""
    s = str(value or "").strip()
    if not s:
        return ""
    m = re.search(r"(10\.\d{4,9}/\S+)", s)
    if m:
        return "doi:" + m.group(1).lower().rstrip(".,;")
    m = re.search(r"\b(W\d{4,})\b", s, re.I)
    if m:
        return m.group(1).upper()
    return s.lower()


def norm_orcid(value) -> str:
    m = re.search(r"(\d{4}-\d{4}-\d{4}-\d{3}[\dXx])", str(value or ""))
    return m.group(1).upper() if m else ""


def norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (title or "").lower()).strip()


def clean_text(s) -> str:
    """Strip HTML tags and entities, collapse whitespace."""
    s = html.unescape(re.sub(r"<[^>]+>", "", str(s or "")))
    return re.sub(r"\s+", " ", s).strip()


def clean_name(name: str) -> str:
    name = clean_text(name)
    if name.count(",") == 1:  # "Reed, Derek D." -> "Derek D. Reed"
        last, first = [p.strip() for p in name.split(",")]
        if first and last and len(first.split()) <= 4:
            name = f"{first} {last}"
    # "Steven R Hursh" -> "Steven R. Hursh"; "Jaime K DEVINE" -> "Jaime K. Devine"
    name = re.sub(r"(?<![\w.])([A-Z])(?![\w.'\u2019-])", r"\1.", name)
    name = " ".join(w.capitalize() if len(w) > 3 and w.isalpha() and w.isupper() else w
                    for w in name.split())
    return name


_ROMAN = re.compile(r"^(?=[IVX])(X{0,3})(IX|IV|V?I{0,3})$")


def fix_caps(title: str) -> str:
    """Titles that arrive in ALL CAPS become sentence case: first word and the
    word after a colon capitalized, Roman numerals kept."""
    letters = [c for c in title if c.isalpha()]
    if len(letters) < 8 or any(c.islower() for c in letters):
        return title
    words, out, cap_next = title.split(" "), [], True
    for w in words:
        core = w.strip(":;,.()")
        if _ROMAN.match(core) and len(core) > 1:
            new = w
        elif cap_next:
            new = w[:1].upper() + w[1:].lower()
        else:
            new = w.lower()
        out.append(new)
        cap_next = w.endswith((":", "?", "!"))
    return " ".join(out)


def to_int(value):
    try:
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def split_list(value, sep=",") -> list[str]:
    return [p.strip() for p in str(value or "").split(sep) if p.strip()]


def abstract_text(inv) -> str:
    if not inv:
        return ""
    pos = {}
    for word, idxs in inv.items():
        for i in idxs:
            pos[i] = word
    return " ".join(pos[i] for i in sorted(pos))


# -------------------------------------------------------------- data access

def fetch_json(url: str, params: dict) -> dict:
    import requests

    key = os.environ.get("OPENALEX_API_KEY", "").strip()
    if key:
        params = {**params, "api_key": key}
    last = None
    for attempt in range(5):
        try:
            r = requests.get(url, params=params, timeout=60,
                             headers={"User-Agent": "ibr-publications-feed"})
            if r.status_code == 200:
                return r.json()
            last = f"HTTP {r.status_code}: {r.text[:300]}"
            if r.status_code in (400, 401, 403, 404):
                break
        except Exception as exc:  # network trouble: retry
            last = repr(exc)
        time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"OpenAlex request failed ({last})")


def fetch_works(filter_expr: str) -> list[dict]:
    if os.environ.get("OPENALEX_API_KEY", "").strip():
        return _fetch_with_cursor(filter_expr)
    return _fetch_by_years(filter_expr, 1900, dt.date.today().year + 1)


def _fetch_with_cursor(filter_expr: str) -> list[dict]:
    works, cursor = [], "*"
    while cursor:
        page = fetch_json(API, {"filter": filter_expr, "per_page": 200,
                                "cursor": cursor, "select": SELECT})
        works.extend(page.get("results", []))
        cursor = (page.get("meta") or {}).get("next_cursor")
        if not page.get("results"):
            break
    return works


def _fetch_by_years(filter_expr: str, y0: int, y1: int) -> list[dict]:
    """Without an API key OpenAlex serves only the first page (200 works) of
    any query, so split the year range until every slice fits in one page."""
    page = fetch_json(API, {"filter": f"{filter_expr},publication_year:{y0}-{y1}",
                            "per_page": 200, "select": SELECT})
    results = page.get("results", [])
    count = (page.get("meta") or {}).get("count", 0)
    if count <= len(results):
        return results
    if y0 >= y1:
        log(f"WARNING: {count} works in {y0}, only {len(results)} fetched. Add an OPENALEX_API_KEY.")
        return results
    mid = (y0 + y1) // 2
    return _fetch_by_years(filter_expr, y0, mid) + _fetch_by_years(filter_expr, mid + 1, y1)


def load_sheet(source) -> dict[str, list[dict]]:
    """Read the control workbook. `source` is a path or bytes. Returns
    {tab: [row dicts]} with lower-cased, underscore-joined header names."""
    from openpyxl import load_workbook

    wb = load_workbook(io.BytesIO(source) if isinstance(source, bytes) else source,
                       read_only=True, data_only=True)
    tabs_by_name = {ws.title.strip().lower(): ws for ws in wb.worksheets}
    out = {}
    for tab in SHEET_TABS:
        rows = []
        ws = tabs_by_name.get(tab)
        if ws is not None:
            it = ws.iter_rows(values_only=True)
            header = next(it, None) or []
            keys = [re.sub(r"\W+", "_", str(h or "").strip().lower()).strip("_") for h in header]
            for raw in it:
                row = {k: ("" if v is None else str(v).strip())
                       for k, v in zip(keys, raw) if k}
                if any(row.values()):
                    rows.append(row)
        out[tab] = rows
    return out


def download_sheet(sheet_id: str) -> bytes:
    import requests

    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
    r = requests.get(url, timeout=60)
    ctype = r.headers.get("content-type", "")
    if r.status_code != 200 or "spreadsheetml" not in ctype:
        raise RuntimeError(
            "Could not download the control sheet "
            f"(HTTP {r.status_code}, {ctype or 'no content type'}). "
            "Check that CONTROL_SHEET_ID is right and the sheet is shared as "
            "'Anyone with the link: Viewer'.")
    return r.content


# ------------------------------------------------------------ record shaping

def tag_work(text: str, tag_defs: list[dict], funders: str = "", title: str = "",
             keywords: str = "") -> list[str]:
    """A tag applies when one of its patterns matches the text (or one of its
    optional "funders" names matches a funder) and none of its optional
    "exclude" patterns does. By default the text is title + abstract +
    OpenAlex keywords and topics. "where": "title" narrows that to the title;
    "where": "title_keywords" to the title and OpenAlex keywords, which skips
    passing mentions in abstracts."""
    out = []
    for t in tag_defs:
        scope = {"title": title, "title_keywords": title + " \n " + keywords}.get(t.get("where"), text)
        hit = any(re.search(p, scope, re.I) for p in t.get("patterns", []))
        hit = hit or any(f.lower() in funders.lower() for f in t.get("funders", []))
        if hit and not any(re.search(p, text + " " + scope, re.I) for p in t.get("exclude", [])):
            out.append(t["label"])
    return out


def shape_work(w: dict, cfg: dict, ibr_orcids: dict, source: str) -> dict:
    inst = "https://openalex.org/" + cfg["institution_id"]
    year = w.get("publication_year")
    authors = []
    for a in w.get("authorships") or []:
        author = a.get("author") or {}
        name = clean_name(a.get("raw_author_name") or author.get("display_name") or "")
        if not name:
            continue
        ibr = any((i or {}).get("id") == inst for i in a.get("institutions") or [])
        orcid = norm_orcid(author.get("orcid"))
        if not ibr and orcid in ibr_orcids:
            lo, hi = ibr_orcids[orcid]
            ibr = (lo or 0) <= (year or 0) <= (hi or 9999)
        authors.append({"name": name, "ibr": bool(ibr)})

    loc = w.get("primary_location") or {}
    src = loc.get("source") or {}
    venue = clean_text(loc.get("raw_source_name") or src.get("display_name") or "")
    bib = w.get("biblio") or {}
    pages = bib.get("first_page") or ""
    if pages and bib.get("last_page") and bib["last_page"] != pages:
        pages = f"{pages}–{bib['last_page']}"

    title = clean_text(w.get("display_name") or "")
    if title.endswith(".") and not title.endswith("..."):
        title = title[:-1]  # APA-style titles arrive with a trailing period
    title = fix_caps(title)
    funders = "; ".join(dict.fromkeys(
        f.get("display_name", "") for f in (w.get("funders") or []) if isinstance(f, dict)))
    topics = " ; ".join(t.get("display_name", "") for t in (w.get("topics") or [])
                        if (t.get("score") or 0) >= cfg.get("min_topic_score", 0.3))
    keywords = " ; ".join(k.get("display_name", "") for k in (w.get("keywords") or [])
                          if (k.get("score") or 0) >= cfg.get("min_topic_score", 0.3))
    haystack = " \n ".join([title, abstract_text(w.get("abstract_inverted_index")),
                            keywords, topics])

    wid = (w.get("id") or "").rsplit("/", 1)[-1]
    doi = (w.get("doi") or "").replace("https://doi.org/", "")
    return {
        "id": wid,
        "doi": doi,
        "title": title,
        "authors": authors,
        "venue": venue,
        "year": year,
        "date": w.get("publication_date") or (f"{year}-01-01" if year else ""),
        "volume": bib.get("volume") or "",
        "issue": bib.get("issue") or "",
        "pages": pages,
        "url": w.get("doi") or loc.get("landing_page_url") or w.get("id") or "",
        "type": w.get("type") or "",
        "tags": tag_work(haystack, cfg["tags"], funders, title, keywords),
        "funders": funders,
        "source": source,
    }


def parse_authors(value: str) -> list[dict]:
    """'Derek D. Reed*; Jane Doe' -> names, with a trailing * marking IBR authors."""
    out = []
    for part in split_list(value, ";"):
        ibr = part.endswith("*")
        out.append({"name": clean_text(part.rstrip("* ")), "ibr": ibr})
    return out


def canon_tags(labels: list[str], cfg: dict) -> list[str]:
    known = {t["label"].lower(): t["label"] for t in cfg["tags"]}
    known.update({k.lower(): v for k, v in cfg.get("tag_aliases", {}).items()})  # renamed tags
    seen, out = set(), []
    for lab in labels:
        lab = known.get(lab.lower(), lab)
        if lab.lower() not in seen:
            seen.add(lab.lower())
            out.append(lab)
    order = {t["label"]: i for i, t in enumerate(cfg["tags"])}
    return sorted(out, key=lambda x: (order.get(x, 999), x.lower()))


# -------------------------------------------------------------------- build

def build(cfg: dict, raw_inst: list[dict], raw_by_orcid: dict[str, list[dict]],
          sheet: dict[str, list[dict]]) -> tuple[list[dict], list[dict]]:
    """Returns (published items, catalog rows)."""
    ibr_orcids = {}
    for row in sheet["orcids"]:
        o = norm_orcid(row.get("orcid"))
        if o:
            ibr_orcids[o] = (to_int(row.get("start_year")), to_int(row.get("end_year")))

    records: dict[str, dict] = {}
    for w in raw_inst:
        rec = shape_work(w, cfg, ibr_orcids, "institution")
        if rec["id"]:
            records.setdefault(rec["id"], rec)
    for orcid, works in raw_by_orcid.items():
        lo, hi = ibr_orcids.get(orcid, (None, None))
        for w in works:
            y = w.get("publication_year") or 0
            if (lo and y < lo) or (hi and y > hi):
                continue
            rec = shape_work(w, cfg, ibr_orcids, "orcid")
            if rec["id"]:
                records.setdefault(rec["id"], rec)

    hide = {norm_work_id(r.get("work_id")) for r in sheet["hide"]} - {""}
    overrides = {}
    for r in sheet["overrides"]:
        k = norm_work_id(r.get("work_id"))
        if k:
            overrides[k] = r

    def keys(rec):
        ks = {rec["id"].upper()}
        if rec["doi"]:
            ks.add("doi:" + rec["doi"].lower())
        return ks

    include = set(cfg["include_types"])
    for rec in records.values():
        for k in keys(rec):
            ov = overrides.get(k)
            if not ov:
                continue
            if ov.get("title"):
                rec["title"] = clean_text(ov["title"])
            if ov.get("authors"):
                rec["authors"] = parse_authors(ov["authors"])
            if ov.get("journal"):
                rec["venue"] = clean_text(ov["journal"])
            if to_int(ov.get("year")):
                rec["year"] = to_int(ov["year"])
                rec["date"] = f"{rec['year']}-01-01"
            if ov.get("type"):
                rec["type"] = ov["type"].strip().lower()
            tags = set(rec["tags"]) | set(split_list(ov.get("add_tags")))
            drop = {t.lower() for t in split_list(ov.get("remove_tags"))}
            rec["tags"] = [t for t in tags if t.lower() not in drop]
        rec["tags"] = canon_tags(rec["tags"], cfg)
        if keys(rec) & hide:
            rec["status"] = "hidden"
        elif rec["type"] not in include:
            rec["status"] = "excluded-type"
        elif not rec["title"]:
            rec["status"] = "excluded-no-title"
        else:
            rec["status"] = "shown"

    # Duplicates among shown records: same DOI or same title. Keep the one
    # with a DOI, then the most recent.
    best: dict[str, dict] = {}
    for rec in sorted(records.values(),
                      key=lambda r: (bool(r["doi"]), r["date"] or ""), reverse=True):
        if rec["status"] != "shown":
            continue
        ks = [k for k in ("doi:" + rec["doi"].lower() if rec["doi"] else "",
                          "t:" + norm_title(rec["title"])) if k]
        if any(k in best for k in ks):
            rec["status"] = "duplicate"
            continue
        for k in ks:
            best[k] = rec

    for i, r in enumerate(sheet["manual"]):
        title = clean_text(r.get("title"))
        if not title:
            continue
        year = to_int(r.get("year"))
        mid = "manual-" + hashlib.sha1(f"{title}|{year}".encode()).hexdigest()[:10]
        link = r.get("link", "").strip()
        if link.startswith("10."):
            link = "https://doi.org/" + link
        records[mid] = {
            "id": mid, "doi": "", "title": title,
            "authors": parse_authors(r.get("authors")),
            "venue": clean_text(r.get("journal")), "year": year,
            "date": f"{year}-01-01" if year else "",
            "volume": r.get("volume", ""), "issue": r.get("issue", ""),
            "pages": r.get("pages", ""), "url": link,
            "type": (r.get("type") or "article").strip().lower(),
            "tags": canon_tags(split_list(r.get("tags")), cfg),
            "funders": "", "source": "manual", "status": "shown",
        }

    ordered = sorted(records.values(),
                     key=lambda r: (-(r["year"] or 0), r["date"] or "", r["title"].lower()))
    ordered.sort(key=lambda r: r["date"] or "", reverse=True)
    ordered.sort(key=lambda r: r["year"] or 0, reverse=True)

    public_fields = ("id", "title", "authors", "venue", "year", "volume",
                     "issue", "pages", "url", "type", "tags")
    items = [{k: r[k] for k in public_fields} for r in ordered if r["status"] == "shown"]
    catalog = [{
        "status": r["status"], "work_id": r["id"], "year": r["year"] or "",
        "type": r["type"], "title": r["title"],
        "authors": "; ".join(a["name"] + ("*" if a["ibr"] else "") for a in r["authors"]),
        "journal": r["venue"], "doi": r["doi"], "tags": ", ".join(r["tags"]),
        "funders": r["funders"], "found_by": r["source"],
        "openalex_url": "" if r["source"] == "manual" else f"https://openalex.org/{r['id']}",
    } for r in ordered]
    return items, catalog


def write_outputs(cfg: dict, items: list[dict], catalog: list[dict]) -> None:
    out_json = ROOT / "docs" / "data" / "publications.json"
    out_csv = ROOT / "catalog" / "catalog.csv"
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_csv.parent.mkdir(parents=True, exist_ok=True)

    tag_order = [t["label"] for t in cfg["tags"]]
    extra = sorted({t for i in items for t in i["tags"]} - set(tag_order), key=str.lower)
    today = dt.date.today().isoformat()
    generated = today
    # Keep the previous date stamp when nothing changed, unless it is over a
    # week old. That gives one commit a week at minimum, which keeps GitHub
    # from pausing the schedule on an idle repository.
    if out_json.exists():
        try:
            old = json.loads(out_json.read_text(encoding="utf-8"))
            age = (dt.date.today() - dt.date.fromisoformat(old.get("generated", "1970-01-01"))).days
            if old.get("items") == items and age < 7:
                generated = old["generated"]
        except Exception:
            pass
    payload = {"generated": generated, "count": len(items),
               "tags": tag_order + extra, "items": items}
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")

    cols = ["status", "work_id", "year", "type", "title", "authors", "journal",
            "doi", "tags", "funders", "found_by", "openalex_url"]
    with out_csv.open("w", newline="", encoding="utf-8-sig") as f:
        wr = csv.DictWriter(f, fieldnames=cols)
        wr.writeheader()
        wr.writerows(catalog)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixture", help="JSON file of OpenAlex works to use instead of the API")
    ap.add_argument("--sheet", help="local .xlsx to use instead of the Google Sheet")
    args = ap.parse_args()

    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    empty = {t: [] for t in SHEET_TABS}

    sheet_id = os.environ.get("CONTROL_SHEET_ID", "").strip()
    m = re.search(r"/d/([A-Za-z0-9_-]{20,})", sheet_id)  # a full address was pasted
    if m:
        sheet_id = m.group(1)
    if args.sheet:
        sheet = load_sheet(args.sheet)
    elif sheet_id:
        sheet = load_sheet(download_sheet(sheet_id))  # a failure stops the run
    else:
        log("No CONTROL_SHEET_ID set: running without a hide list, overrides or ORCID list.")
        sheet = empty
    log("Control sheet: " + ", ".join(f"{len(sheet[t])} {t}" for t in SHEET_TABS))

    raw_by_orcid: dict[str, list[dict]] = {}
    if args.fixture:
        fx = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        raw_inst = fx.get("institution", [])
        raw_by_orcid = fx.get("orcid", {})
    else:
        raw_inst = fetch_works(f"authorships.institutions.id:{cfg['institution_id']}")
        for row in sheet["orcids"]:
            o = norm_orcid(row.get("orcid"))
            if not o or o in raw_by_orcid:
                continue
            flt = f"authorships.author.orcid:https://orcid.org/{o}"
            if to_int(row.get("start_year")):
                flt += f",from_publication_date:{to_int(row['start_year'])}-01-01"
            if to_int(row.get("end_year")):
                flt += f",to_publication_date:{to_int(row['end_year'])}-12-31"
            raw_by_orcid[o] = fetch_works(flt)
    log(f"OpenAlex: {len(raw_inst)} works by institution, "
        f"{sum(len(v) for v in raw_by_orcid.values())} by ORCID ({len(raw_by_orcid)} people)")

    if not args.fixture and len(raw_inst) < 50:
        raise RuntimeError(
            f"Only {len(raw_inst)} institution works came back; expected about 200. "
            "Stopping so the live page keeps its last good list.")

    items, catalog = build(cfg, raw_inst, raw_by_orcid, sheet)
    write_outputs(cfg, items, catalog)

    counts = {}
    for row in catalog:
        counts[row["status"]] = counts.get(row["status"], 0) + 1
    log("Result: " + ", ".join(f"{v} {k}" for k, v in sorted(counts.items())))
    tagc = {}
    for i in items:
        for t in i["tags"]:
            tagc[t] = tagc.get(t, 0) + 1
    log("Tags: " + ", ".join(f"{k} {v}" for k, v in tagc.items())
        + f"; untagged {sum(1 for i in items if not i['tags'])}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
