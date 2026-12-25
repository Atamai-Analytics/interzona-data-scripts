"""Sampling frame for the project track record: company announcements of copper scoping, pre-feasibility and feasibility studies, 2005-2015, from SEC EDGAR
full-text search (public US government data). The frame is fixed by the filing date and the search words, before any outcome is looked up, so projects that
were never built are included. Read only: writes to edgar_cache/track_record, not to the database.

Usage: python study_track_record_frame.py search | fetch
"""
import collections, hashlib, html, json, os, re, sys, threading, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
MODE = sys.argv[1]; sys.argv = ["x", "none"]
from edgar_fetch import UA, CACHE
sys.stdout.reconfigure(encoding="utf-8")
OUT = os.path.join(CACHE, "track_record"); os.makedirs(OUT, exist_ok=True)
QUERIES = ['"feasibility study" copper "net present value"', '"prefeasibility study" copper "net present value"', '"pre-feasibility study" copper "net present value"',
           '"preliminary economic assessment" copper "net present value"', '"scoping study" copper "net present value"', '"feasibility study" copper NPV "results"',
           '"preliminary assessment" copper NPV', '"feasibility study" lithium NPV', '"preliminary economic assessment" lithium NPV']

def fetch(url, path):
    if os.path.exists(path): return open(path, "rb").read()
    for k in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Encoding": "identity"}), timeout=60) as r: b = r.read()
            open(path, "wb").write(b); time.sleep(0.2); return b
        except urllib.error.HTTPError as e:
            if e.code != 500 or k == 3: raise
            time.sleep(1.5 * (k + 1))

def search():
    hits, failed = {}, []
    for y in range(2005, 2016):
        for q in QUERIES:
            n = 0
            while n < 300:
                u = "https://efts.sec.gov/LATEST/search-index?" + urllib.parse.urlencode({"q": q, "forms": "6-K,8-K", "dateRange": "custom", "startdt": f"{y}-01-01", "enddt": f"{y}-12-31", "from": n})
                try: h = json.loads(fetch(u, os.path.join(OUT, "s_" + hashlib.md5(u.encode()).hexdigest() + ".json")))["hits"]
                except Exception as e: failed.append((y, q, n, str(e)[:60])); break
                for x in h["hits"]:
                    s = x["_source"]; hits.setdefault(x["_id"], {"id": x["_id"], "company": s["display_names"][0], "cik": s["ciks"][0], "date": s["file_date"], "type": s.get("file_type"), "q": []})["q"].append(q)
                n += len(h["hits"])
                if not h["hits"] or n >= h["total"]["value"]: break
    json.dump(list(hits.values()), open(os.path.join(OUT, "hits.json"), "w", encoding="utf-8"), indent=1)
    print("documents", len(hits), "companies", len({h["cik"] for h in hits.values()}), "by year", sorted(collections.Counter(h["date"][:4] for h in hits.values()).items())); print("failed searches", failed)

CAP = 1_500_000  # bytes read of each filing: results are stated at the top; the largest filings are whole annual reports
_lock, _next = threading.Lock(), [0.0]
def pace():
    """At most 5 requests a second over all workers (the SEC asks for under 10)."""
    with _lock:
        t = max(time.time(), _next[0]); _next[0] = t + 0.2
    time.sleep(max(0, t - time.time()))

def doc(h):
    acc, name = h["id"].split(":", 1); u = f"https://www.sec.gov/Archives/edgar/data/{int(h['cik'])}/{acc.replace('-', '')}/{urllib.parse.quote(name)}"
    path = os.path.join(OUT, "d_" + hashlib.md5(u.encode()).hexdigest() + ".txt")
    if os.path.exists(path): b = open(path, "rb").read(CAP)
    else:
        for k in range(3):
            try:
                pace()
                with urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": UA, "Accept-Encoding": "identity"}), timeout=60) as r: b = r.read(CAP)
                break
            except Exception as e:
                if k == 2: return {**h, "url": u, "error": str(e)[:80]}
                time.sleep(3 * (k + 1))
        open(path + ".part", "wb").write(b); os.replace(path + ".part", path)
    t = html.unescape(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", " ", b.decode("utf-8", "replace"))))
    flat = re.sub(r"\s+", " ", t)[:600_000]; study, npv = [], []
    for s in re.split(r"(?<=[.;:]) (?=[A-Z])", flat):
        if len(study) < 5 and re.search(r"feasibility study|preliminary (economic )?assessment|scoping study", s, re.I): study.append(s[:350])
        if len(npv) < 3 and re.search(r"net present value|\bNPV", s) and re.search(r"\d", s): npv.append(s[:350])
    return {**h, "url": u, "chars": len(flat), "head": flat[:700], "study": study, "npv": npv, "copper": len(re.findall(r"\bcopper\b", flat, re.I)), "lithium": len(re.findall(r"\blithium\b", flat, re.I))}

def fetch_docs():
    hits = json.load(open(os.path.join(OUT, "hits.json"), encoding="utf-8"))
    with ThreadPoolExecutor(5) as pool: rows = list(pool.map(doc, hits))
    json.dump(rows, open(os.path.join(OUT, "docs.json"), "w", encoding="utf-8"), indent=1, ensure_ascii=False)
    bad = [r for r in rows if "error" in r]; print("read", len(rows) - len(bad), "unreadable", len(bad), [(r["url"], r["error"]) for r in bad[:5]])

{"search": search, "fetch": fetch_docs}[MODE]()
