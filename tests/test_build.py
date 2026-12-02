"""Offline test of the build logic. Run: python tests/test_build.py

Uses made-up records shaped like OpenAlex responses, so it needs no network.
"""
import json
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import build as B  # noqa: E402

IBR = {"id": "https://openalex.org/I4210128658", "display_name": "Institutes for Behavior Resources"}
KU = {"id": "https://openalex.org/I146416000", "display_name": "University of Kansas"}


def inv(text):
    out = {}
    for i, w in enumerate(text.split()):
        out.setdefault(w, []).append(i)
    return out


def work(n, title, typ="article", year=2025, authors=(("Test Author", None, True),),
         doi=True, abstract="", venue="Journal of Tests", topics=(), keywords=(), date=None):
    return {
        "id": f"https://openalex.org/W{9000000 + n}",
        "doi": f"https://doi.org/10.9999/test.{n}" if doi else None,
        "display_name": title, "publication_year": year,
        "publication_date": date or f"{year}-06-01", "type": typ,
        "authorships": [{"author": {"display_name": a, "orcid": f"https://orcid.org/{o}" if o else None},
                         "raw_author_name": a, "institutions": [IBR] if ibr else [KU]}
                        for a, o, ibr in authors],
        "primary_location": {"landing_page_url": "https://example.org/x",
                             "raw_source_name": venue, "source": {"display_name": venue}},
        "biblio": {"volume": "12", "issue": "3", "first_page": "100", "last_page": "110"},
        "abstract_inverted_index": inv(abstract) if abstract else None,
        "topics": [{"display_name": t, "score": s} for t, s in topics],
        "keywords": [{"display_name": k, "score": s} for k, s in keywords],
    }


INST = [
    work(1, "Cross-commodity purchase tasks and alcohol demand.", abstract="A behavioral economic framework of demand", year=2026),
    work(2, "A review of human abuse potential testing", typ="review", abstract="delay discounting and demand"),
    work(3, "Correction to: something", typ="erratum"),
    work(4, "Poster on sleep", typ="conference-abstract"),
    work(5, "On-demand streaming habits", abstract="on-demand services and job demands"),
    work(6, "Sleepiness and <i>fatigue</i> in shift workers &amp; pilots", typ="book-chapter", year=2019,
         authors=(("Hursh, Steven R.", None, True), ("Jane Doe", None, False))),
    work(7, "Duplicate Title Here", year=2020),
    work(8, "Duplicate title here", year=2020, doi=False),
    work(9, "Tornado shelters", topics=(("Decision-Making and Behavioral Economics", 0.001),)),
    work(10, "Not ours at all"),
    work(11, "Garbled naem", year=2001),
]
ORCID = {"0000-0001-2345-6789": [
    work(20, "Paper listing only a university", year=2026, authors=(("Staff Person", "0000-0001-2345-6789", False),)),
    work(21, "Paper from before joining IBR", year=2010, authors=(("Staff Person", "0000-0001-2345-6789", False),)),
    work(1, "Cross-commodity purchase tasks and alcohol demand.", year=2026),
]}


def make_sheet(path):
    from openpyxl import Workbook
    wb = Workbook()
    wb.remove(wb.active)
    tabs = {
        "orcids": [["name", "orcid", "start_year", "end_year", "notes"],
                   ["Staff Person", "https://orcid.org/0000-0001-2345-6789", 2024, None, ""]],
        "hide": [["work_id", "title", "reason"],
                 ["https://openalex.org/W9000010", "Not ours at all", "other institute"]],
        "overrides": [["work_id", "title", "authors", "journal", "year", "type", "add_tags", "remove_tags", "notes"],
                      ["W9000011", "Garbled name, fixed", "Derek D. Reed*; Jane Doe", "", "", "", "Sleep, OBM", "", ""],
                      ["10.9999/test.5", "", "", "", "", "", "", "Demand", ""]],
        "manual": [["title", "authors", "journal", "year", "volume", "issue", "pages", "link", "type", "tags", "notes"],
                   ["A hand-entered chapter", "Derek D. Reed*", "Some Handbook", 2024, "", "", "1-20", "10.1000/xyz", "book-chapter", "discounting", ""]],
    }
    for name, rows in tabs.items():
        ws = wb.create_sheet(name)
        for r in rows:
            ws.append(r)
    wb.save(path)


def main():
    cfg = json.loads((ROOT / "config.json").read_text())
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "control.xlsx"
        make_sheet(p)
        sheet = B.load_sheet(str(p))
    items, catalog = B.build(cfg, INST, ORCID, sheet)
    by_title = {i["title"]: i for i in items}
    status = {c["work_id"]: c["status"] for c in catalog}

    assert status["W9000003"] == "excluded-type" and status["W9000004"] == "excluded-type"
    assert status["W9000002"] == "shown", "reviews count as journal articles"
    assert status["W9000010"] == "hidden"
    assert {status["W9000007"], status["W9000008"]} == {"shown", "duplicate"}
    assert status["W9000007"] == "shown", "keep the copy that has a DOI"
    assert status["W9000021"] if "W9000021" in status else True
    assert "W9000021" not in status, "ORCID works before start_year are dropped"
    assert status["W9000020"] == "shown"

    t1 = by_title["Cross-commodity purchase tasks and alcohol demand"]
    assert t1["tags"] == ["Behavioral Economics", "Demand"], t1["tags"]
    assert by_title["A review of human abuse potential testing"]["tags"] == ["Demand", "Discounting"]
    assert by_title["On-demand streaming habits"]["tags"] == [], "on-demand and plural demands don't match"
    ch = by_title["Sleepiness and fatigue in shift workers & pilots"]
    assert ch["tags"] == ["Fatigue", "Sleep"] and ch["authors"][0] == {"name": "Steven R. Hursh", "ibr": True}
    assert by_title["Tornado shelters"]["tags"] == [], "low-score topics are ignored"
    fx = by_title["Garbled name, fixed"]
    assert fx["tags"] == ["Sleep", "OBM"] and fx["authors"][0]["ibr"] and not fx["authors"][1]["ibr"]
    sp = by_title["Paper listing only a university"]
    assert sp["authors"][0]["ibr"], "ORCID-list author is marked IBR within their dates"
    man = by_title["A hand-entered chapter"]
    assert man["tags"] == ["Discounting"] and man["url"] == "https://doi.org/10.1000/xyz"
    assert [i["year"] for i in items] == sorted((i["year"] for i in items), reverse=True)
    assert all("cited_by_count" not in i for i in items)
    assert B.norm_work_id("https://doi.org/10.3386/w12345") == "doi:10.3386/w12345"
    print(f"OK: {len(items)} shown of {len(catalog)} catalog rows")


if __name__ == "__main__":
    main()
