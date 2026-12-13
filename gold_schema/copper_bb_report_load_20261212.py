"""Copper build-out ROUND 2, 12 Dec 2026 (same method as copper_report_load_20261212.py): 22 primary company documents - 12 development
studies and 10 producer technical reports (user-approved download; files in D:/CriticalMineralsDB/Documents/RAG/Ingest/copper2_20261212,
source URLs in _source_urls.txt there, NorthMet EDGAR report converted to text in txt/).
Figures in copper2_report_spec_20261212.json (built by copper2_report_spec_build_20261212.py). Existing projects reused: Yellowhead 3486,
Kwanika 3493, Schaft Creek 3509, Copper Mountain 3515, Gibraltar 3518, Red Chris 3523.
Usage: python -E -X utf8 copper_bb_report_load_20261212.py [--dry | --undo]
BLACK BUTTE variant: PFS (Jul 2026) + strategic-review release (Oct 2026); also moves occurrence 578208 from the town centroid to the
project centre stated in the PFS (46.77, -110.90; s4) - --undo restores the old point.
"""
import os, re, sys, time, json, requests, psycopg2
import pymupdf
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_copper_bb_20261212"
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/copper2_20261212"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"
LOC_NOTE = " | 12 Dec 2026: moved to the approximate project centre stated in the Black Butte PFS (46.77, -110.90; Section 4); Johnny Lee and Lowry deposits"
OLD_ACC = "TOWN_CENTROID"
SPEC = json.load(open(os.path.join(HERE, "copper_bb_report_spec_20261212.json"), encoding="utf-8"))
CU = 1106
# source URLs written at download time (user-approved list, 12 Dec 2026)
URL = dict(l.split(None, 1) for l in open(f"{ROOT}/_source_urls.txt", encoding="utf-8").read().split("\n") if l.strip())
URL = {k: v.strip() for k, v in URL.items()}
# character ranges of txt/<name>.txt used as library text for the EDGAR report (Section 1 summary, 14.6-15 resources/reserves, 22 economics)
HTM_RANGES = {"NorthMet_FS_NI43101_2018": [[43285, 74062], [275301, 293536], [562552, 576495]]}


def text_of(d):
    path = f"{ROOT}/{d['file']}"
    if path.endswith(".htm"):
        name = d["file"][:-4]
        s = open(f"{ROOT}/txt/{name}.txt", encoding="utf-8").read()
        return path, "[page 1]\n" + "\n[...]\n".join(s[a:b] for a, b in HTM_RANGES[name])
    doc = pymupdf.open(path)
    out = []
    for a, b in d["pages"]:
        for i in range(a - 1, min(b, doc.page_count)):
            out.append(f"[page {i + 1}]\n{doc[i].get_text()}")
        out.append("\n[...]\n")
    return path, "\n".join(out)


def embed(texts):
    for attempt in range(4):
        try:
            r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {ENV['VOYAGE_API_KEY']}"},
                              json={"input": texts, "model": "voyage-3-large", "input_type": "document"}, timeout=180)
            r.raise_for_status()
            return [d["embedding"] for d in r.json()["data"]]
        except Exception as e:
            print("embed retry", attempt, e, file=sys.stderr); time.sleep(3 + 3 * attempt)
    raise RuntimeError("embedding failed")


def chunks_of(text, label):
    page, out, buf, start = 1, [], [], None
    for tok in re.split(r"(\[page \d+\])", text):
        m = re.fullmatch(r"\[page (\d+)\]", tok)
        if m: page = int(m.group(1)); continue
        for w in tok.split():
            if start is None: start = page
            buf.append(w)
            if len(buf) >= TARGET:
                out.append((start, " ".join(buf))); buf = buf[-OVERLAP:]; start = page
    if len(buf) > OVERLAP or not out: out.append((start or 1, " ".join(buf)))
    return [(p, f"[{label}] {t}") for p, t in out]


g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by' = %s", (TAG,))
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,))
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,))
    c.execute("UPDATE core.occurrences SET geom=ST_SetSRID(ST_MakePoint(-110.903887,46.545302),4326), position_accuracy=%s, comments=replace(comments, %s, ''), modified_by=NULL WHERE occurrence_id=578208 AND modified_by=%s", (OLD_ACC, LOC_NOTE, TAG))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT position_accuracy FROM core.occurrences WHERE occurrence_id=578208"); _acc = c.fetchone()[0]
c.execute("UPDATE core.occurrences SET geom=ST_SetSRID(ST_MakePoint(-110.90,46.77),4326), position_accuracy='AREA_CENTROID', comments=coalesce(comments,'')||%s, modified_by=%s, modified_date=now() WHERE occurrence_id=578208",
          (LOC_NOTE, TAG))
COMP, PRJ = {}, {}
for k, (name, tick, exch) in SPEC["companies"].items():
    c.execute("INSERT INTO core.companies (name, ticker, exchange, company_type, primary_commodity_id, created_by) VALUES (%s,%s,%s,'MINING',%s,%s) RETURNING company_id",
              (name, tick, exch, CU, TAG))
    COMP["NEW:" + k] = c.fetchone()[0]
tot = [0, 0, 0]
for d in SPEC["docs"]:
    occ = d["occ"]; comp = COMP.get(d["comp"], d["comp"])
    if d["prj"] == "NEW":
        c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                     SELECT %s, %s, o.jurisdiction_id, %s, %s, o.geom, %s, o.occurrence_id, 'PROJECT', %s FROM core.occurrences o WHERE o.occurrence_id = %s RETURNING project_id""",
                  (comp, d["pname"], d["pstat"], d["pcom"], f"{d['company']}. Latest study: {d['title']} (library, loaded 12 Dec 2026).", TAG, occ))
        pid = c.fetchone()[0]
    elif str(d["prj"]).startswith("SAME:"):
        pid = PRJ[d["prj"][5:]]
    else:
        pid = d["prj"]
    PRJ[d["file"]] = pid
    c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id = %s", (occ,)); jur = c.fetchone()[0]
    path, text = text_of(d)
    text = re.sub(r"[ \t]+", " ", text)
    label = re.sub(r"\s*\(.*$", "", d["title"])[:90]
    ch = chunks_of(text, label)
    if DRY:
        print(f"DRY {d['file'][:40]:40s} words={len(text.split()):6d} chunks={len(ch):3d} rows={len(d['rows']):3d} facts={len(d['facts']):2d} occ={occ} pid={pid} comp={comp}")
        tot[0] += len(ch); tot[1] += len(d["rows"]); tot[2] += len(d["facts"]) + 1; continue
    vecs = []
    for i in range(0, len(ch), 16):
        vecs += embed([x[1] for x in ch[i:i + 16]]); time.sleep(0.2)
    c.execute("""INSERT INTO docs.documents (title, domain, document_type, company_id, project_id, occurrence_id, jurisdiction_id, publication_date, source_url,
                 file_path, page_count, language, is_active, created_by) VALUES (%s,'TECHNICAL_REPORT',%s,%s,%s,%s,%s,%s,%s,%s,NULL,'en',true,%s) RETURNING document_id""",
              (d["title"], d["dtype"], comp, pid, occ, jur, d["pdate"], URL[d["file"]], path.replace("/", "\\"), TAG))
    did = c.fetchone()[0]
    for idx, ((pg, txt), v) in enumerate(zip(ch, vecs)):
        c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding,
                     embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, jurisdiction_id)
                     VALUES (%s,'TECHNICAL_REPORT',%s,%s,NULL,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s,%s,%s,%s)""",
                  (did, idx, None if path.endswith(".htm") else pg, txt, len(txt.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", VERSION, comp, pid, occ, jur))
    for r in d["rows"]:
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                     grade, grade_unit, contained_metal, contained_metal_unit, competent_person, source_document_id, is_active, created_by, source_system, comments)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,NULL,%s,true,%s,'COMPANY_STATEMENT',%s)""",
                  (r["occ"] or occ, r["commodity_id"], r["class"], r["standard"], r["eff"] or d["pdate"], r["t"], r["tu"], r["grade"], r["gu"], r["cont"], r["cu"],
                   did, TAG, r["note"] + ("" if r["eff"] else " [effective date not stated; report date used]")))
    study = re.sub(r"\s*\(.*$", "", d["title"]) + f" ({d['pdate'][:7]})"
    for x in d["facts"]:
        c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit,
                     fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'HIGH')""",
                  (did, occ, pid, comp, x["type"], x["text"], x["value"], x["unit"], json.dumps({"study": study, "source": label, "loaded_by": TAG})))
    c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_data, extraction_confidence)
                 VALUES (%s,%s,%s,%s,'full_report_reference',%s,%s,'HIGH')""", (did, occ, pid, comp, URL[d["file"]], json.dumps({"study": study, "loaded_by": TAG})))
    g.commit(); tot[0] += len(ch); tot[1] += len(d["rows"]); tot[2] += len(d["facts"]) + 1
    print(f"OK doc {did} {d['file'][:40]}: {len(ch)} chunks, {len(d['rows'])} rows, {len(d['facts']) + 1} facts, project {pid}", flush=True)
if DRY: g.rollback()
print("TOTAL chunks", tot[0], "rows", tot[1], "facts", tot[2], "companies", COMP)
