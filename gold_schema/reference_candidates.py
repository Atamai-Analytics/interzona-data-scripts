"""Reference sourcing, step 1 (read-only, downloads nothing): list the works a library document cites, say which are already in the library,
and look up whether each is openly available and under what licence, so the user can choose what to fetch.

For each reference entry on the given PDF pages:
  - parse authors/year/title, DOI and URLs
  - library check: docs.documents source_url contains the DOI / URL, or a title similarity (pg_trgm) >= 0.5
  - OpenAlex lookup (by DOI, else by title search; no API key, no contact details sent): open-access status, licence, PDF/landing URL,
    work type, citation count
  - relevance score: critical-minerals keywords in the title (a rough sort key, not a judgement)
Writes <out>/<stem>_references.csv and a short markdown table of the open, not-yet-held candidates. Fetching is a separate, approved step.

Usage: python reference_candidates.py <pdf> --pages 41,58-60,70-71 --doc <document_id> --out <folder> [--max 200]
"""
import os, re, sys, csv, json, time, urllib.parse
import requests, psycopg2, pymupdf

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
UA = {"User-Agent": "interzona-reference-check/1.0 (research library tool)"}
KEYS = ["critical", "mineral", "raw material", "rare earth", "lithium", "cobalt", "nickel", "copper", "graphite", "gallium", "germanium",
        "tungsten", "antimony", "manganese", "platinum", "vanadium", "niobium", "tantalum", "battery", "magnet", "mining", "mine", "smelt",
        "refin", "supply chain", "export restriction", "export control", "stockpil", "economic security", "trade", "processing", "recycl"]


def arg(name, default=None):
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv else default


def pages(spec):
    out = []
    for part in spec.split(","):
        a, _, b = part.partition("-")
        out += list(range(int(a), int(b or a) + 1))
    return out


def entries(text):
    text = re.sub(r"-\n(?=[a-z])", "", text)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\S*CRITICAL MINERALS, INTERNATIONAL TRADE AND ECONOMIC SECURITY © OECD \d{4}\s*", " ", text)
    text = re.sub(r"^\s*References\s*", "", text)
    if len(re.findall(r"\[\d+\]\.?", text)) > 5:          # OECD style: each entry ends with [n].
        parts = re.split(r"(?<=\[\d\])\.?\s+|(?<=\[\d\d\])\.?\s+", text)
    else:                                                   # author (year) style
        parts = re.split(r"(?<=\.)\s+(?=[A-Z][A-Za-z'\-]+,\s+[A-Z][^()]{0,150}\((?:19|20)\d\d[a-z]?\))", text)
    return [p.strip() for p in parts if len(p.strip()) > 25]


def parse(e):
    year = re.search(r"\(((?:19|20)\d\d)[a-z]?(?:, [^)]*)?\)", e)
    title = re.search(r"[“\"]([^”\"]{8,300})[”\"]", e)
    if not title:   # book / report title after "(year)," up to the next comma
        m = re.search(r"\((?:19|20)\d\d[a-z]?\),\s*([^,]{8,250})", e)
        title = m
    doi = re.search(r"10\.\d{4,9}/[^\s\]\[]+", e)
    urls = re.findall(r"https?://[^\s\]\[]+", e)
    return {
        "authors": e[: year.start()].strip(" ,") if year else "",
        "year": year.group(1) if year else "",
        "title": (title.group(1) if title else e[:160]).strip(" ,."),
        "doi": doi.group(0).rstrip(".,)") if doi else "",
        "url": (urls[0].rstrip(".,)") if urls else ""),
        "raw": e[:600],
    }


def openalex(r):
    try:
        if r["doi"]:
            j = requests.get("https://api.openalex.org/works/doi:" + urllib.parse.quote(r["doi"]), headers=UA, timeout=20)
            if j.status_code == 200: return j.json()
        if len(r["title"]) > 15:
            q = urllib.parse.quote(r["title"][:200])
            j = requests.get(f"https://api.openalex.org/works?search={q}&per-page=1", headers=UA, timeout=20)
            if j.status_code == 200 and j.json().get("results"):
                w = j.json()["results"][0]
                a = set(re.findall(r"[a-z]{4,}", r["title"].lower())); b = set(re.findall(r"[a-z]{4,}", (w.get("title") or "").lower()))
                if a and len(a & b) / len(a) >= 0.7: return w
    except requests.RequestException:
        pass
    return None


def main():
    pdf, doc_id, out = sys.argv[1], arg("--doc"), arg("--out")
    d = pymupdf.open(pdf)
    text = "\n".join(d[p - 1].get_text() for p in pages(arg("--pages")))
    refs, seen = [], set()
    for e in entries(text):   # the same work cited in several chapters' lists counts once
        r = parse(e); k = (r["doi"] or re.sub(r"\W+", "", r["title"].lower()))[:120]
        if k not in seen: seen.add(k); refs.append(r)
    refs = refs[: int(arg("--max", "200"))]
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
    g.set_session(readonly=True); c = g.cursor()
    rows = []
    for r in refs:
        held = ""
        keys = [k for k in (r["doi"], r["url"]) if k]
        for k in keys:
            c.execute("SELECT document_id FROM docs.documents WHERE is_active AND source_url ILIKE %s LIMIT 1", ("%" + k.split("://")[-1][:120] + "%",))
            x = c.fetchone()
            if x: held = f"doc {x[0]} (url)"; break
        if not held and len(r["title"]) > 15:
            c.execute("SELECT document_id, similarity(title, %s) s FROM docs.documents WHERE is_active AND title %% %s ORDER BY s DESC LIMIT 1", (r["title"], r["title"]))
            x = c.fetchone()
            if x and x[1] >= 0.5: held = f"doc {x[0]} (title {x[1]:.2f})"
        w = openalex(r); time.sleep(0.15)
        oa = (w or {}).get("open_access") or {}
        best = (w or {}).get("best_oa_location") or {}
        score = sum(k in r["title"].lower() for k in KEYS)
        rows.append({**{k: r[k] for k in ("authors", "year", "title", "doi", "url")}, "held": held,
                     "openalex": (w or {}).get("id", ""), "type": (w or {}).get("type", ""), "cited_by": (w or {}).get("cited_by_count", ""),
                     "is_oa": oa.get("is_oa", ""), "oa_status": oa.get("oa_status", ""), "licence": best.get("license") or "",
                     "pdf_url": best.get("pdf_url") or "", "landing": best.get("landing_page_url") or "", "relevance": score, "raw": r["raw"]})
    os.makedirs(out, exist_ok=True)
    stem = os.path.splitext(os.path.basename(pdf))[0]
    with open(os.path.join(out, f"{stem}_references.csv"), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    held = sum(1 for r in rows if r["held"]); oa = [r for r in rows if not r["held"] and r["is_oa"] is True]
    print(f"doc {doc_id}: {len(rows)} references | already held {held} | found in OpenAlex {sum(1 for r in rows if r['openalex'])} | open access, not held {len(oa)}")
    print("by licence (open, not held):", dict(sorted(((l, sum(1 for r in oa if (r['licence'] or 'unknown') == l)) for l in {r['licence'] or 'unknown' for r in oa}), key=lambda x: -x[1])))
    oa.sort(key=lambda r: (-r["relevance"], -(r["cited_by"] or 0)))
    with open(os.path.join(out, f"{stem}_open_candidates.md"), "w", encoding="utf-8") as f:
        f.write(f"# Open-access references of document {doc_id} not yet in the library\n\n| # | Year | Title | Licence | Relevance | Cited by | Link |\n|---|---|---|---|---|---|---|\n")
        for i, r in enumerate(oa, 1):
            f.write(f"| {i} | {r['year']} | {r['title'][:110]} | {r['licence'] or 'unknown'} | {r['relevance']} | {r['cited_by']} | {r['pdf_url'] or r['landing'] or r['url']} |\n")
    for r in oa[:15]: print(f"  {r['year']} | {r['title'][:90]} | {r['licence'] or '?'} | rel {r['relevance']} | {(r['pdf_url'] or r['landing'])[:70]}")


if __name__ == "__main__":
    main()
