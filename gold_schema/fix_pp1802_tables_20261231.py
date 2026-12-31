"""USGS PP 1802 chapters J (graphite), M (niobium-tantalum), P (rhenium) and U (vanadium): their deposit tables were stored column by column, so names and
figures did not line up. Rebuilds the passages of each library document: the running text exactly as the loader splits it but without the table pages, plus
one line per deposit and a ranking. Rows: data/pp1802_tables_mjpu_20261231.json (rejoined by position on the page).
Usage: python -X utf8 fix_pp1802_tables_20261231.py --dry questions.txt | --apply | --undo     (--dry loads, searches, then rolls back)"""
import sys, os, re, json, requests
import rag_ingest_manifest as rim
from load_gbase_grids_20261222 import connect
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingested/wiki_refs_20261230"
BACKUP = os.path.join(HERE, "data", "pp1802_mjpu_chunks_backup_20261231.json")
T = json.load(open(os.path.join(HERE, "data", "pp1802_tables_mjpu_20261231.json"), encoding="utf-8"))
MAN = {m["file"]: m for m in json.load(open(os.path.join(ROOT, "manifest_wiki_refs_20261230.json"), encoding="utf-8"))}
NO = {"n.d.", "NA", "—", "None", "?", ""}
def num(s):
    x = [float(v.replace(",", "")) for v in re.findall(r"[\d,]*\.?\d+", s)]
    return None if s in NO or not x else (min(x), max(x))
def mass(v):
    f = lambda x: f"{x/1e6:,.2f} million t" if x >= 999500 else f"{x:,.0f} t" if x < 10000 else f"{round(x, -3):,.0f} t"
    return f(v[0]) if v[1] - v[0] < 1e-9 * v[1] + .01 else f"{f(v[0])} to {f(v[1])}"
def mul(a, b, k): return None if not a or not b else (a[0] * b[0] * k, a[1] * b[1] * k)
opt = lambda r, k, lab: "" if r[k] in NO else f"; {lab}{r[k]}"
pos = lambda r: f". Position {r['lat']}, {r['lon']}"
OLD = " HOW TO READ IT: most figures date from about 2013 or earlier and use different bases (resources, reserves, past production), so the order is indicative: use current company reports for today's resources."
def j_line(r):
    t = r["tons"]; a = "tonnage not given" if t in NO else f"{t.lower()} tonnage (not quantified)" if t in ("Large", "Small") else f"{t} t of ore"
    c = mul(num(t), num(r["grade"]), .01)
    return f"{r['id']}. {r['name']}, {'' if r['state'] in NO else r['state'] + ', '}{r['country']}: {a}" + ("" if r["grade"] in NO else f" at {r['grade']}% carbon") + (f"; about {mass(c)} of contained graphite (calculated)" if c else "") + opt(r, "ore", "ore type: ") + opt(r, "op", "operation: ") + opt(r, "dev", "status: ") + f"; record: {r['rec'].lower()}" + pos(r) + "."
def m_vals(r): return mul(num(r["tons"]), num(r["nb"]), 1e4), mul(num(r["tons"]), num(r["ta"]), 1e4)
def m_line(r):
    n, t = m_vals(r); g = [f"{r[k]}% {l}" for k, l in (("nb", "Nb2O5"), ("ta", "Ta2O5")) if r[k] not in NO]
    c = [f"{mass(v)} of {l}" for v, l in ((n, "Nb2O5"), (t, "Ta2O5")) if v]
    return f"{r['name']}, {r['country']} ({r['type']}): " + ("tonnage not given" if r["tons"] in NO else f"{r['tons']} million t") + (" at " + " and ".join(g) if g else ", grade not given") + (f" ({r['cat']})" if r["cat"] not in NO else "") + (f"; about {' and '.join(c)} (calculated)" if c else "") + (" [the printed Ta2O5 grade is far above the chapter's own range for this deposit type, below 0.05%: probably a misplaced figure, do not use it]" if r["name"] == "Motzfeldt" else "") + opt(r, "age", "age: ") + pos(r) + f". Source: {r['refs']}."
def p_line(r):
    g = [f"{r[k]}{u}" for k, u in (("cu", "% Cu"), ("mo", "% Mo"), ("au", " g/t Au"), ("re", " g/t Re")) if r[k] not in NO]
    s = f"{r['name']}, {r['country']} ({r['band'].replace(' deposits', '').lower()}, {r['sub']}; {r['tect'][0].lower() + r['tect'][1:]}): {r['tons']} million t at {', '.join(g)}; contained rhenium {r['cre']} t, contained molybdenum {r['cmo']} t; Mo:Re ratio {r['ratio']}; rhenium in molybdenite {r['avg']} ppm on average"
    if r["min"] not in NO: s += f" (range {r['min']} to {r['max']})"
    if r["name"] == "Snowfields": s += " [the printed contained molybdenum does not match tonnage x grade, which gives about 176,000 t]"
    return s + f". Sources: {r['refs']}."
def u_line(r):
    s = f"{r['id']}. {r['name']}, {'' if r['dist'] in NO else r['dist'] + ', '}{r['country']} ({r['type']}): " + ("tonnage and grade not given" if r["tons"] in NO else f"{r['tons']} million t at {r['grade']}% V2O5, containing {r['cont']} million t of V2O5" + opt(r, "prod", "basis: ").replace("; basis: ", " (basis: ").rstrip() + ("" if r["prod"] in NO else ")"))
    if r["id"] == "4": s += " [the printed content does not match tonnage x grade, which gives about 1.8 million t]"
    if r["id"] == "72": s += " [the printed tonnage is unusually small, possibly a unit error in the source: check the company's current report]"
    if r["id"] == "17": s += " [the printed longitude lacks its minus sign]"
    return s + pos(r) + f". Source: {r['refs']}."
def rank(rows, val, show, n):
    x = sorted([(sum(val(r)) / 2, r) for r in rows if val(r)], key=lambda q: -q[0]); return "; ".join(f"{i}. {show(r)}" for i, (_, r) in enumerate(x[:n], 1)), len(x)
def tops(f):
    R = T[f]
    if f == "j":
        v = lambda r: mul(num(r["tons"]), num(r["grade"]), .01); s, n = rank(R, v, lambda r: f"{r['name']}, {r['country']}: {mass(v(r))} ({r['tons']} t of ore at {r['grade']}% carbon, {r['ore'].lower()})", 30)
        return [("Table J3 ranking", f"Largest graphite deposits and districts of the world, ranked by contained graphite. Calculated for this library from table J3 of USGS Professional Paper 1802-J (Robinson and others, 2017) as ore tonnage x carbon grade; the ranking is not in the USGS report. {s}." + OLD + f" Only {n} of the 108 deposits in the table have both a tonnage and a grade; the rest cannot be ranked. Flake, amorphous and lump graphite are different products, so tonnages of different types are not like for like. Jixi is its amorphous entry; the chapter's text puts local flake resources in the Jixi area above 360 million metric tons. More recent discoveries may be missing from this 2017 table.")]
    if f == "m":
        a, b = (lambda r: m_vals(r)[0]), (lambda r: None if r["name"] == "Motzfeldt" else m_vals(r)[1]); sh = lambda v, k, l: lambda r: f"{r['name']}{' (' + r['cat'].lower() + ')' if r['name'] in ('Araxá', 'Catalão I') else ''}, {r['country']}: {mass(v(r))} ({r['tons']} million t at {r[k]}% {l})"
        odd = " Yichun and Nanping (China), Etykinskoye and Alakhinskoye (Russia), Beauvoir-Echassieres (France) and Iron Hill (United States) have unusually small printed tonnages, possibly unit errors in the source: do not use them to rank. Motzfeldt (Greenland) is left out of the tantalum ranking: its printed 0.185% Ta2O5 is far above the chapter's own range for this deposit type (below 0.05%), so it is probably a misplaced figure, and its niobium grade should be checked against a current report too."
        return [("Table M4 ranking", f"Largest niobium deposits of the world, ranked by contained niobium pentoxide (Nb2O5). Calculated for this library from table M4 of USGS Professional Paper 1802-M (Schulz and others, 2017) as tonnage x grade; the ranking is not in the USGS report. {rank(R, a, sh(a, 'nb', 'Nb2O5'), 22)[0]}. Largest tantalum deposits of the world, ranked by contained tantalum pentoxide (Ta2O5), on the same basis: {rank(R, b, sh(b, 'ta', 'Ta2O5'), 22)[0]}." + OLD + " Several deposits appear more than once because the table lists separate ore types." + odd)]
    if f == "p":
        v = lambda r: num(r["cre"]); s, n = rank(R, v, lambda r: f"{r['name']}, {r['country']}: {r['cre']} t ({r['tons']} million t at {r['re']} g/t Re)", 20)
        return [("Table P2 ranking", f"Which deposits contain the most rhenium? The largest rhenium deposits of the world, ranked by tons of contained rhenium: porphyry copper and porphyry molybdenum deposits, as printed in table P2 of USGS Professional Paper 1802-P (John and others, 2017), which covers {n} porphyry deposits. {s}." + OLD + " Rhenium is a by-product here: it sits in molybdenite and is recovered only where molybdenum concentrate is roasted with the right equipment, so contained rhenium is not what can be recovered. Strata-bound copper deposits (Kupferschiefer in Poland, Dzhezkazgan in Kazakhstan) also hold rhenium and are not in this table.")]
    v = lambda r: num(r["cont"]); s, n = rank(R, v, lambda r: f"{r['name']}, {r['country']} ({r['type']}): {r['cont']} million t of V2O5 ({r['tons']} million t at {r['grade']}% V2O5)", 30)
    return [("Table U1 ranking", f"Largest vanadium deposits of the world, ranked by contained vanadium pentoxide (V2O5) as printed in table U1 of USGS Professional Paper 1802-U (Kelley and others, 2017). VTM = vanadiferous titanomagnetite, SSV = sandstone-hosted vanadium. {s}." + OLD + f" Only {n} of the 81 deposits in the table have figures; major ones without figures include deposits in China, Russia and South Africa, so a missing name does not mean a small deposit. Julia Creek's printed content (1.1) does not match its tonnage x grade (about 1.8 million t).")]
CH = {"j": (1114, "J3", j_line, "Location, grade, tonnage and other data for selected graphite deposits and districts of the world", range(18, 24)),
      "m": (1117, "M4", m_line, "Location, grade, tonnage and other data for selected niobium-tantalum deposits of the world. LCT = lithium-cesium-tantalum; M+In+If = measured, indicated and inferred resources", range(20, 24)),
      "p": (1120, "P2", p_line, "Rhenium data for selected porphyry copper and porphyry molybdenum deposits of the world", range(48, 58)),
      "u": (1125, "U1", u_line, "Location, grade, tonnage and other data for selected vanadium deposits of the world. VTM = vanadiferous titanomagnetite; SSV = sandstone-hosted vanadium", range(14, 19))}
full_pages = rim.page_texts
def build(f):
    doc, tab, line, title, pages = CH[f]; m = MAN[f"pp1802{f}.pdf"]; path = os.path.join(ROOT, m["file"]); lab = f"[{m['label']}] "
    rim.page_texts = full_pages; before = rim.build_chunks(path, m)
    rim.page_texts = lambda p, q: [x for x in full_pages(p, q) if x[0] not in pages]; body = rim.build_chunks(path, m)
    tb = [(pages[0], h, lab + t) for h, t in tops(f)]; cur, words = [], 0
    def flush():
        if cur:
            cs = list(dict.fromkeys(r["country"] for r in cur)); tb.append((cur[0]["page"], f"Table {tab}", lab + f"Table {tab}. {title}. One line per deposit; this part covers {', '.join(cs)}.\n" + "\n".join(line(r) for r in cur)))
    for r in T[f]:
        n = len(line(r).split())
        if words + n > 760: flush(); cur, words = [], 0
        cur.append(r); words += n
    flush()
    i = max(k for k, b in enumerate(body) if b[0] < pages[0]) + 1
    return before, [(p, ty, None, t) for p, ty, t in body[:i]] + [(p, "BODY", h, t) for p, h, t in tb] + [(p, ty, None, t) for p, ty, t in body[i:]]
if __name__ == "__main__":
    g, c = connect(); docs = [v[0] for v in CH.values()]
    if "--undo" in sys.argv:
        old = json.load(open(BACKUP, encoding="utf-8")); c.execute("DELETE FROM docs.document_chunks WHERE document_id = ANY(%s)", (docs,))
        for o in old: c.execute(f"INSERT INTO docs.document_chunks ({','.join(o)}) VALUES ({','.join(['%s'] * len(o))})", list(o.values()))
        g.commit(); print("restored", len(old)); sys.exit()
    c.execute("SELECT conrelid::regclass::text FROM pg_constraint WHERE contype='f' AND confrelid='docs.document_chunks'::regclass"); print("tables pointing at passages:", c.fetchall())
    allold, prev = [], []
    for f in CH:
        doc = CH[f][0]; c.execute("SELECT * FROM docs.document_chunks WHERE document_id=%s ORDER BY chunk_index", (doc,)); cols = [d[0] for d in c.description]
        old = [{k: (v if isinstance(v, (int, str, type(None))) else str(v)) for k, v in zip(cols, r)} for r in c.fetchall()]; allold += old
        assert not any((o["section_heading"] or "").startswith("Table") for o in old), "already loaded"
        before, new = build(f); same = [o["content"] for o in old] == [b[2] for b in before]
        assert same, f"doc {doc}: stored passages differ from a fresh split, not touching them"
        V = []
        for i in range(0, len(new), 16): V += rim.embed([x[3] for x in new[i:i + 16]])
        c.execute("DELETE FROM docs.document_chunks WHERE document_id=%s", (doc,)); o = old[0]
        for i, ((pg, ty, head, txt), v) in enumerate(zip(new, V)):
            c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding, embedding_model, embedding_version, section_type)
                         VALUES (%s,%s,%s,%s,%s,%s,%s,%s::vector,%s,%s,%s)""", (doc, o["domain"], i, pg, head, txt, len(txt.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", o["embedding_model"], o["embedding_version"], ty))
        tb = [x for x in new if x[2]]; print(f"doc {doc} ({f}): {len(old)} passages -> {len(new)}, of which table {len(tb)}; {len(T[f])} deposits; words {[len(x[3].split()) for x in tb]}"); prev += [x[3] for x in tb]
    if "--apply" in sys.argv:
        json.dump(allold, open(BACKUP, "w", encoding="utf-8"), ensure_ascii=False); g.commit(); print("loaded; backup", BACKUP); sys.exit()
    open(os.path.join(HERE, "previews", "pp1802_tables_20261231.md"), "w", encoding="utf-8").write("\n\n---\n\n".join(prev))
    Q = [x.strip() for x in open(sys.argv[sys.argv.index("--dry") + 1], encoding="utf-8") if x.strip()]
    r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {rim.ENV['VOYAGE_API_KEY']}"}, json={"input": Q, "model": "voyage-3-large", "input_type": "query"}, timeout=60); r.raise_for_status()
    for q, e in zip(Q, r.json()["data"]):
        c.execute("""SELECT s.document_id, s.page_number, (SELECT coalesce(section_heading,'') FROM docs.document_chunks k WHERE k.chunk_id=s.chunk_id), (SELECT left(title,60) FROM docs.documents d WHERE d.document_id=s.document_id) FROM docs.hybrid_search(%s,%s::vector,NULL,NULL,NULL,NULL,NULL,NULL,
                     ARRAY['DISCLAIMER','TABLE_OF_CONTENTS','GLOSSARY','LEGAL','HEADER_FOOTER','REFERENCES']::varchar[],150,5,2) s""", (q, "[" + ",".join(map(str, e["embedding"])) + "]"))
        print("##", q, "->", " / ".join(f"{a}:{b or '-'} {h}".strip() if h else f"{a} {t[:28]}" for a, b, h, t in c.fetchall()))
    g.rollback(); print("rolled back, nothing changed")
