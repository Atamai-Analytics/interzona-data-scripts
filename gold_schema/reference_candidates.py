"""Reference sourcing, step 1 (read-only, downloads nothing): list the works a library document cites, say which are already in the library,
and look up whether each is openly available and under what licence, so the user can choose what to fetch.

For each reference entry on the given PDF pages:
  - parse authors/year/title, DOI and URLs
  - library check: docs.documents source_url contains the DOI / URL, or a title similarity (pg_trgm) >= 0.5
  - OpenAlex lookup (by DOI, else by title search; no API key, no contact details sent): open-access status, licence, PDF/landing URL,
    work type, citation count
  - relevance score: critical-minerals keywords in the title (a rough sort key, not a judgement)
Writes <out>/<stem>_references.csv and a short markdown table of the open, not-yet-held candidates. Fetching is a separate, approved step.

Citation styles handled: OECD [n] lists, Author (Year) / Author, I., Year. / Author. Year. lists, numbered endnotes.
Running headers are dropped as short lines repeated across the given pages.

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


YEAR = r"(?:\((?:19|20)\d\d[a-z]?(?:, [^)]*)?\)|[,.] (?:19|20)\d\d[a-z]?\.)"   # (2019) / (2019a, March) / , 2019. / . 2019.


def clean_pages(page_texts):
    """Drop running headers/footers: short lines repeated on 2+ of the pages (digits ignored), lines with a copyright sign, bare page numbers."""
    norm = lambda l: re.sub(r"\d+", "#", l.strip())
    count = {}
    for t in page_texts:
        for k in {norm(l) for l in t.splitlines() if l.strip()}: count[k] = count.get(k, 0) + 1
    keep = []
    for t in page_texts:
        ls = [l for l in t.splitlines() if l.strip()]
        for i, l in enumerate(ls):
            k = norm(l)
            if re.fullmatch(r"\[#\]\.?", k): keep.append(l); continue          # OECD [n] entry markers
            if re.fullmatch(r"[#\s|\uf07c]*", k):
                if i < 3 or i >= len(ls) - 3: continue                          # page number at top/bottom of a page
                keep.append(l.strip()); continue                                 # endnote number mid-page
            if len(k) < 120 and (count.get(k, 0) >= 2 and len(page_texts) >= 2 or "©" in l): continue
            keep.append(l)
        keep.append("")
    text = "\n".join(keep)
    h = re.search(r"^\s*(References|Bibliography|Works cited|End ?notes)\s*$", text, re.M | re.I)
    return text[h.start():] if h else text                                       # skip body text before the first list heading


def entries(text):
    lines = [l.strip() for l in text.splitlines()]
    numbered = sum(bool(re.fullmatch(r"\d{1,3}", l)) for l in lines)
    text = re.sub(r"-\n(?=[a-z])", "", text)
    if len(re.findall(r"\[\d+\]\.?", text)) > 5:            # OECD style: each entry ends with [n].
        flat = re.sub(r"\s+", " ", text)
        flat = re.sub(r"^\s*References\s*", "", flat)
        parts = re.split(r"(?<=\[\d\])\.?\s+|(?<=\[\d\d\])\.?\s+|(?<=\[\d\d\d\])\.?\s+", flat)
    elif sum(bool(re.match(r"\d{1,3}\.\s+[A-Z]", l)) for l in lines) > 5:   # numbered list (MDPI/Vancouver): "12. Surname, I.; ... Title. Journal"
        parts = re.split(r"\n\s*\d{1,3}\.\s+(?=[A-Z])", "\n" + text)
        parts = ["#NUM# " + re.sub(r"\s+", " ", p) for p in parts]
    elif numbered > 5 and numbered > len(re.findall(YEAR, text)) / 2:   # numbered endnotes: a bare number line starts each note
        parts = re.split(r"\n\s*\d{1,3}\s*\n", "\n" + text)
        parts = [re.sub(r"\s+", " ", p) for p in parts]
    else:                                                     # author-year styles: (2019) / , 2019. / . 2019.
        flat = re.sub(r"\s+", " ", text)
        flat = re.sub(r"^\s*(References|Bibliography|Works cited|End ?notes)\s*", "", flat, flags=re.I)
        starts = [0]
        for m in re.finditer(r"(?<=\s)[A-Z][\w'’\-]+(?=[ ,.(])", flat):
            prev = flat[:m.start()].rstrip().split(" ")[-1] if m.start() else ""
            if not (prev.endswith((".", "]", ")")) or "://" in prev or prev.startswith("www.")): continue
            ahead = flat[m.start(): m.start() + 220]
            y = re.search(YEAR, ahead)
            if not y: continue
            seg = ahead[:y.start()]
            if re.search(r"https?://|“|‘|\"", seg): continue
            # the run up to the year must look like an author list: no ordinary lower-case words (journal abbreviations, sentences)
            if [w for w in re.findall(r"\b[a-z]{4,}\b", seg) if w not in ("with", "from")]: continue
            starts.append(m.start())
        parts = [flat[a:b] for a, b in zip(starts, starts[1:] + [len(flat)])]
    return [p.strip() for p in parts if len(p.strip()) > 25]


def parse(e):
    if e.startswith("#NUM# "):   # numbered list: author block "Surname, I.J.; Surname, I." then the title up to the next ". "
        e = e[6:]
        a = re.match(r"((?:[^;.]{2,60}?,\s*(?:[A-Z]\.\s*-?)+;?\s*(?:and\s+)?)+(?:et al\.\s*)?)", e)
        rest = e[a.end():] if a else e
        y = re.search(r"\b((?:19|20)\d\d)\b", rest)
        doi = re.search(r"10\.\d{4,9}/[^\s\]\[]+", e); urls = re.findall(r"https?://[^\s\]\[]+", e)
        return {"authors": a.group(0).strip(" ;,") if a else "", "year": y.group(1) if y else "",
                "title": re.split(r"(?<=[a-z0-9)?])[.;] ", rest.strip())[0].strip(" ,.")[:300],
                "doi": doi.group(0).rstrip(".,)") if doi else "", "url": urls[0].rstrip(".,)") if urls else "", "raw": e[:600]}
    year = re.search(YEAR, e) or re.search(r"\b((?:19|20)\d\d)\b", e)
    yr = re.search(r"(?:19|20)\d\d", year.group(0)).group(0) if year else ""
    title = re.search(r"[“\"‘']([^”\"’]{8,300})[”\"’]", e)
    if title:
        t = title.group(1)
    elif year and year.group(0).startswith("("):          # (year), Title, publisher  /  (year) Title. Journal
        rest = e[year.end():].lstrip(" ,.")
        t = re.split(r", (?=https?://)|(?<=[a-z0-9)])\. |, (?=[A-Z][a-z]+ Publishing)|, Publications Office", rest)[0]
        if e[year.end():].startswith(","): t = t.split(", ")[0] if len(t.split(", ")[0]) >= 25 else t
    elif year:                                               # Author, I., 2019. Title. Journal  /  Author. 2026. Title.
        t = re.split(r"(?<=[a-z0-9)?])\. ", e[year.end():].strip(" ,."))[0]
    else:
        t = e[:160]
    doi = re.search(r"10\.\d{4,9}/[^\s\]\[]+", e)
    urls = re.findall(r"https?://[^\s\]\[]+", e)
    return {
        "authors": e[: year.start()].strip(" ,.") if year and year.start() < 250 else "",
        "year": yr,
        "title": t.strip(" ,.")[:300],
        "doi": doi.group(0).rstrip(".,)") if doi else "",
        "url": (urls[0].rstrip(".,)") if urls else ""),
        "raw": e[:600],
    }


def match_keys(r):
    """Library-match keys that are specific enough: a complete-looking DOI, or a URL with a real path. URLs cut at a PDF line
    break ("https://doi", "http://www", "https://doi.org/10") would otherwise match almost any stored source_url."""
    keys = []
    if re.fullmatch(r"10\.\d{4,9}/\S{5,}", r["doi"]) and not r["doi"].endswith(("/j", "/j.")): keys.append(r["doi"])
    u = r["url"].split("://")[-1]
    if "/" in u and len(u.split("/", 1)[1]) >= 8 and len(u) >= 20 and not re.fullmatch(r"doi\.org/10\.\d+/?\S{0,6}", u):
        keys.append(u)
    return keys


def get(url):
    # Without a key, OpenAlex shares a small daily budget per IP (a title search costs 10 of 1,000 credits). Set OPENALEX_API_KEY
    # in .env (free key, requested by the user themself) for a budget of its own. The key goes in a header, never into output files.
    hdr = {**UA, **({"Authorization": "Bearer " + ENV["OPENALEX_API_KEY"]} if ENV.get("OPENALEX_API_KEY") else {})}
    for i in range(4):   # retry short bursts with back-off rather than record a false "not found"
        try:
            j = requests.get(url, headers=hdr, timeout=25)
            if j.status_code == 200: return j.json()
            if j.status_code == 404: return None
            if j.status_code == 429:
                wait = int(float(j.headers.get("Retry-After", "0") or 0))
                if wait > 120:   # daily budget gone: stop, don't write misleading results
                    sys.exit(f"STOPPED: OpenAlex daily budget used up (resets in {wait // 3600} h {wait % 3600 // 60} min); "
                             "no output written for this document. Add OPENALEX_API_KEY to .env or rerun after the reset.")
                time.sleep(max(wait, 2 * (i + 1))); continue          # short per-second throttle: wait it out
        except (requests.RequestException, ValueError):
            pass
        time.sleep(1.5 * (i + 1))
    sys.exit("STOPPED: OpenAlex kept refusing or failing for one request; no output written for this document.")


def openalex(r):
    if r["doi"]:
        w = get("https://api.openalex.org/works/doi:" + urllib.parse.quote(r["doi"]))
        if w: return w
    if len(r["title"]) > 15:
        q = urllib.parse.quote(re.sub(r"[^\w\s-]", " ", r["title"])[:200])
        j = get(f"https://api.openalex.org/works?search={q}&per-page=1")
        if j and j.get("results"):
            w = j["results"][0]
            a = set(re.findall(r"[a-z]{4,}", r["title"].lower())); b = set(re.findall(r"[a-z]{4,}", (w.get("title") or "").lower()))
            if a and len(a & b) / len(a) >= 0.7 and len(a & b) / max(len(b), 1) >= 0.5: return w   # both ways, so a short query can't match a long unrelated title
    return None


def main():
    pdf, doc_id, out = sys.argv[1], arg("--doc"), arg("--out")
    d = pymupdf.open(pdf)
    text = clean_pages([d[p - 1].get_text() for p in pages(arg("--pages"))])
    refs, seen = [], set()
    for e in entries(text):   # the same work cited in several chapters' lists counts once
        r = parse(e); k = (r["doi"] or re.sub(r"\W+", "", r["title"].lower()))[:120]
        if k not in seen: seen.add(k); refs.append(r)
    refs = refs[: int(arg("--max", "200"))]
    if "--parse-only" in sys.argv:   # check the split/parse without touching the database or OpenAlex
        print(f"{len(refs)} references")
        for r in refs: print(f"  {r['year'] or '----'} | {r['title'][:85]} | {r['doi'] or r['url'][:40]}")
        return
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
    g.set_session(readonly=True); c = g.cursor()
    rows = []
    for r in refs:
        held = ""
        for k in match_keys(r):
            c.execute("SELECT document_id FROM docs.documents WHERE is_active AND source_url ILIKE %s LIMIT 1", ("%" + k[:120] + "%",))
            x = c.fetchone()
            if x: held = f"doc {x[0]} (url)"; break
        if not held and len(r["title"]) > 15:
            c.execute("SELECT document_id, similarity(title, %s) s FROM docs.documents WHERE is_active AND title %% %s ORDER BY s DESC LIMIT 1", (r["title"], r["title"]))
            x = c.fetchone()
            if x and x[1] >= 0.5: held = f"doc {x[0]} (title {x[1]:.2f})"
        w = openalex(r); time.sleep(0.3)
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
