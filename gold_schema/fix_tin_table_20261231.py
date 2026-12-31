"""USGS PP 1802-S (tin, library doc 1123): table S2 runs across facing pages, so the loader stored names and grades apart from tonnages.
Replaces its 11 scrambled passages (chunk_index 23-33) with one line per deposit plus a ranking by contained tin (our arithmetic).
Rows: data/pp1802s_table_s2_20261231.json (100 deposits, rejoined by position on the page).
Usage: python -X utf8 fix_tin_table_20261231.py --dry [questions.txt] | --apply | --undo      (--dry loads, searches, then rolls back)"""
import sys, os, re, json
from load_gbase_grids_20261222 import connect
from rag_ingest_manifest import embed, ENV
HERE = os.path.dirname(os.path.abspath(__file__)); DOC, LO, HI = 1123, 23, 33
BACKUP = os.path.join(HERE, "data", "tin_chunks_backup_20261231.json"); LABEL = "[USGS critical minerals 2017: Tin] "
R = json.load(open(os.path.join(HERE, "data", "pp1802s_table_s2_20261231.json"), encoding="utf-8"))
GROUP = {20, 24, 26, 28, 29, 30, 45, 64, 65, 76, 80, 83, 91, 92, 93}   # regions, company groups or whole mining sectors, not single deposits
NO = {"n.d.", "NA", ""}
num = lambda s: float(s.replace(",", ""))
def tin(r):
    """(low, high) contained tin in tonnes, or None"""
    i, g, t = int(r["id"]), r["grade"], r["tons"]
    if i == 43: return None                                            # 26,200 Mt cannot be right
    if i == 17: v = 39.0e6 * .1175 / 100 + 8.812e6 * .0268 / 100; return v, v
    if i == 79: v = sum(a * b * 1e4 for a, b in ((3.45, .17), (20.47, .30), (28.72, .17), (32.34, .07))); return v, v
    if "contained Sn" in t: v = num(t.split()[0]) * 1e6; return v, v
    if i == 38 or t in NO or t.startswith("Unpub") or g in NO or "kg" in g: return None
    nums = lambda s: [num(x) for x in re.findall(r"[\d,]*\.?\d+", re.sub(r"\(.*", "", s))]
    G, T = nums(g), nums(t); return min(G) * min(T) * 1e4, max(G) * max(T) * 1e4
def amt(v):
    f = lambda x: f"{x/1e6:.2f} million t" if x >= 1e6 - 1 else f"{x:,.0f} t" if x < 10000 else f"{round(x, -3):,.0f} t"
    return f(v[0]) if v[1] - v[0] < 1 else f"{f(v[0])} to {f(v[1])}"
def line(r):
    p = [f"{r['id']}. {r['name']}, {r['state'] + ', ' if r['state'] not in NO else ''}{r['country']}: "]
    t = r["tons"]; yr = re.search(r"\(((?:19|20)\d\d[^)]*)\)", t); q = re.sub(r"\s*\((?:19|20)\d\d[^)]*\)", "", t)
    if "contained Sn" in t: p.append(f"{q.replace(' contained Sn', '')} million t of contained tin")
    elif t in NO: p.append("tonnage not given")
    elif t.startswith("Unpub"): p.append("tonnage and grade unpublished as of July 2013")
    else: p.append(f"{q} million t of ore")
    if r["grade"] not in NO and not r["grade"].startswith("Unpub"): p.append(f" at {r['grade']}{'' if 'kg' in r['grade'] else '% Sn'}")
    if yr: p.append(f" (figure from {yr[1]})")
    if r["cutoff"] not in NO: p.append(f", cut-off {r['cutoff']}% Sn")
    v = tin(r)
    if v and "contained Sn" not in t: p.append(f"; about {amt(v)} of contained tin (calculated)")
    if int(r["id"]) == 43: p.append(" [the printed tonnage of 26,200 million t cannot be right, probably a unit error in the source: do not use it]")
    if int(r["id"]) == 40: p.append(" [the chapter's text, after Cheng and others, 2013, gives about 300 million t at 1% Sn, or about 3 million t of tin]")
    if int(r["id"]) == 79: p.append(" [the calculated figure is for the four named deposits; the district total of 300 million t at 0.25% would be about 750,000 t]")
    p.append(f". {r['cls']}; {r['ore']}" if r["ore"] not in NO else f". {r['cls']}")
    for k, lab in (("op", "operation: "), ("dev", "status: "), ("host", "host rock: "), ("rock", "mineralizing rock: "), ("age", "age: "), ("dims", "dimensions (m): "), ("shape", "shape: ")):
        if r[k] not in NO: p.append(f"; {lab}{r[k]}")
    p.append(f". Position {r['lat'].replace('–', '-')}, {r['lon'].replace('–', '-')}. Sources: {r['refs']}." if r["refs"] not in NO else ".")
    return "".join(p)
def build():
    rk = sorted([(sum(tin(r)) / 2, r) for r in R if tin(r) and r["id"] != "71"], key=lambda x: -x[0])
    top = [f"{n}. {r['name'].split(' (Pitinga')[0] + (' (Pitinga)' if r['id'] == '24' else '')}, {r['country'].split(' (')[0]}{' [region or group]' if int(r['id']) in GROUP else ''}: {amt(tin(r))}"
           + (f" ({y[1]})" if (y := re.search(r"\(((?:19|20)\d\d)", r["tons"])) else "") for n, (_, r) in enumerate(rk[:30], 1)]
    out = [(47, "Table S2 ranking", LABEL + "Largest tin deposits and districts of the world, ranked by contained tin (metric tons of tin). Calculated for this library from table S2 of USGS Professional "
            "Paper 1802-S (Kamilli and others, 2017) as resource tonnage x tin grade; the ranking is not in the USGS report. The year of each tonnage is in brackets. " + "; ".join(top) + ". HOW TO READ IT: "
            "the figures date from 1962 to 2013 and use different bases (some are resources before mining, some include placers, some are whole regions or company groups), so the order is indicative and many "
            "deposits have since been mined or re-estimated: use current company reports for today's resources. Gejiu is 1.00 million t from the table's 1985 figure; the chapter's text gives about 300 million t of "
            "ore at 1% tin, or about 3 million t of tin (Cheng and others, 2013), and calls it the largest primary tin district in the world. Neves-Corvo is the four named deposits only. Left out: Xiaolonghe, "
            "China (its printed tonnage of 26,200 million t cannot be right), and deposits with no tonnage or grade, among them the Kinta tin field (Malaysia), the Tenasserim Valley (Burma), Rooiberg (South "
            "Africa) and Pirquitas (Argentina). Bisie (DR Congo) is not in the table. For comparison, USGS put world tin reserves at 4.7 million t at the end of 2016.")]
    cur, words = [], 0
    def flush():
        if cur:
            cs = list(dict.fromkeys(r["country"].split(" (")[0] for r in cur))
            out.append((cur[0]["page_left"], "Table S2", LABEL + f"Table S2. Location, grade, tonnage and other data for selected tin deposits of the world with more than 1,000 metric tons of contained tin, deposits "
                        f"{cur[0]['id']} to {cur[-1]['id']} ({', '.join(cs)}). Rows rejoined from facing pages S34 to S53; 'contained tin (calculated)' is our arithmetic. " + "\n".join(line(r) for r in cur)))
    for r in R:
        n = len(line(r).split())
        if words + n > 760: flush(); cur, words = [], 0
        cur.append(r); words += n
    flush(); return out
if __name__ == "__main__":
    g, c = connect()
    if "--undo" in sys.argv:
        old = json.load(open(BACKUP, encoding="utf-8")); c.execute("DELETE FROM docs.document_chunks WHERE document_id=%s AND section_heading IN ('Table S2','Table S2 ranking')", (DOC,))
        c.execute("UPDATE docs.document_chunks SET chunk_index = chunk_index + 1000 WHERE document_id=%s AND chunk_index >= %s", (DOC, LO))
        n = c.execute("SELECT min(chunk_index) FROM docs.document_chunks WHERE document_id=%s AND chunk_index >= 1000", (DOC,)) or c.fetchone()[0]
        c.execute("UPDATE docs.document_chunks SET chunk_index = chunk_index - %s WHERE document_id=%s AND chunk_index >= 1000", (n - HI - 1, DOC))
        for o in old:
            c.execute(f"INSERT INTO docs.document_chunks ({','.join(o)}) VALUES ({','.join(['%s'] * len(o))})", list(o.values()))
        g.commit(); print("restored", len(old)); sys.exit()
    C = build(); print(len(C), "passages, words:", [len(x[2].split()) for x in C])
    c.execute("SELECT count(*) FROM docs.document_chunks WHERE document_id=%s AND section_heading LIKE 'Table S2%%'", (DOC,)); assert c.fetchone()[0] == 0, "already loaded"
    c.execute("SELECT * FROM docs.document_chunks WHERE document_id=%s AND chunk_index BETWEEN %s AND %s ORDER BY chunk_index", (DOC, LO, HI))
    cols = [d[0] for d in c.description]; old = [{k: (v if isinstance(v, (int, str, type(None))) else str(v)) for k, v in zip(cols, r)} for r in c.fetchall()]
    assert len(old) == 11 and all("Table S2" in o["content"] for o in old)
    V = embed([x[2] for x in C])
    c.execute("DELETE FROM docs.document_chunks WHERE document_id=%s AND chunk_index BETWEEN %s AND %s", (DOC, LO, HI))
    d = len(C) - 11
    c.execute("UPDATE docs.document_chunks SET chunk_index = chunk_index + 1000 WHERE document_id=%s AND chunk_index > %s", (DOC, HI))
    c.execute("UPDATE docs.document_chunks SET chunk_index = chunk_index - 1000 + %s WHERE document_id=%s AND chunk_index > 1000", (d, DOC))
    o = old[0]
    for i, ((pg, head, txt), v) in enumerate(zip(C, V)):
        c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding, embedding_model, embedding_version, section_type, company_id,
                     project_id, occurrence_id, commodity_id, jurisdiction_id) VALUES (%s,%s,%s,%s,%s,%s,%s,%s::vector,%s,%s,'BODY',%s,%s,%s,%s,%s)""",
                  (DOC, o["domain"], LO + i, pg, head, txt, len(txt.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", o["embedding_model"], o["embedding_version"], o["company_id"], o["project_id"], o["occurrence_id"], o["commodity_id"], o["jurisdiction_id"]))
    if "--apply" in sys.argv:
        json.dump(old, open(BACKUP, "w", encoding="utf-8"), ensure_ascii=False); g.commit(); print("loaded; backup", BACKUP); sys.exit()
    import requests
    prev = os.path.join(HERE, "previews", "tin_table_20261231.md"); open(prev, "w", encoding="utf-8").write("\n\n---\n\n".join(x[2] for x in C)); print("preview", prev)
    Q = [x.strip() for x in open(sys.argv[sys.argv.index("--dry") + 1], encoding="utf-8") if x.strip()]
    r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {ENV['VOYAGE_API_KEY']}"}, json={"input": Q, "model": "voyage-3-large", "input_type": "query"}, timeout=60); r.raise_for_status()
    for q, e in zip(Q, r.json()["data"]):
        c.execute("""SELECT s.document_id, s.page_number, (SELECT section_heading FROM docs.document_chunks k WHERE k.chunk_id=s.chunk_id), (SELECT left(title,70) FROM docs.documents d WHERE d.document_id=s.document_id) FROM docs.hybrid_search(%s,%s::vector,NULL,NULL,NULL,NULL,NULL,NULL,
                     ARRAY['DISCLAIMER','TABLE_OF_CONTENTS','GLOSSARY','LEGAL','HEADER_FOOTER','REFERENCES']::varchar[],150,5,2) s""", (q, "[" + ",".join(map(str, e["embedding"])) + "]"))
        print("##", q); [print("  ", *x) for x in c.fetchall()]
    g.rollback(); print("rolled back, nothing changed")
