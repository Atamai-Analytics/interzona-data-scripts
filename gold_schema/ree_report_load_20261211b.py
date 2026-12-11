"""Part 2 (Bear Lodge, fetched from EDGAR with SEC_USER_AGENT): same loader, own tag and spec ree_report_spec_20261211b.json.
Rare-earth build-out 11 Dec 2026 (same method as tungsten_report_load_20261211.py): 20 primary company documents for 18 non-China
rare-earth projects (user-approved download, files in D:/CriticalMineralsDB/Documents/RAG/Ingest/ree_20261211).
Figures were extracted to ree_report_spec_20261211.json (page-referenced; aggregates that would double count dropped; Caldeira uses the
DFS reserve, not the superseded 16 Jul release; Phalaborwa tables read from the RNS images; Elk Creek tonnages are SHORT tons).
Creates 8 companies, 2 occurrences (approximate REGIONAL points), new projects where none existed, links existing projects that had no
occurrence; loads summary pages as library text (company filings), resource rows and fs_ facts.
Usage: python -E ree_report_load_20261211.py [--dry | --undo]
"""
import os, re, sys, time, json, html, requests, psycopg2
import fitz   # pymupdf
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_ree_20261211b"
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/ree_20261211"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"

SPEC = json.load(open(os.path.join(HERE, "ree_report_spec_20261211b.json"), encoding="utf-8"))
REE = 1123
LINK_IF_NULL = []      # existing projects with no occurrence: linked to the spec occurrence
ASX = "https://asx.api.markitdigital.com/asx-research/1.0/file/"
URL = {"BearLodge_SK1300_TRS_20240229_exec_summary.txt": "https://www.sec.gov/Archives/edgar/data/1419806/000110465924030555/tm247778d1_ex96-1.htm",
 "Phalaborwa_PFS_RNS_20261208.html": "https://irtools.co.uk/112/story/09aefc78-1212-457c-94e0-b380ab17ef0b",
 "HalleckCreek_PFS_20261119.pdf": ASX + "2924-03163845-2A1711609", "Goschen_DFS_20260921.pdf": ASX + "2924-03137452-3A702116",
 "Colossus_DFS_20260820.pdf": ASX + "2924-03123536-6A1339367",
 "ElkCreek_FS_NI43101_2026.pdf": "https://niocorp.com/wp-content/uploads/NioCorp-NI-43-101-Technical-Report-Feasibility-Study-Elk-Creek-Project_FINAL.pdf",
 "Caldeira_DFS_20260731.pdf": ASX + "2924-03116166-6A1336468", "Caldeira_OreReserve_2026.pdf": ASX + "2924-03111497-6A1334074",
 "Yangibana_DFS_revised_20260713.pdf": ASX + "2924-03110389-6A1333593", "Koppamurra_PFS_20260625.pdf": ASX + "2924-03103797-2A1679335",
 "Ashram_PEA_202606.pdf": ASX + "2924-03098089-6A1328645", "Nolans_FID_20260521.pdf": ASX + "2924-03092206-6A1326343",
 "Nolans_Clarification_20260617.pdf": ASX + "2924-03101207-6A1329840", "Donald_Ph1_BFS_20260331.pdf": ASX + "2924-03073797-2A1663293",
 "BrownsRange_DFS_20250915.pdf": ASX + "2924-02993411-6A1283863", "Dubbo_Scoping_20250711.pdf": "https://announcements.asx.com.au/asxpdf/20250711/pdf/06lq7vsvvk6yms.pdf",
 "Nechalacho_Scoping_20250728.pdf": ASX + "2924-02971521-6A1275044", "Tanbreez_PEA_20250331.pdf": "https://www.criticalmetalscorp.com/wp-content/uploads/2025/11/Tanbreez-PEA-03312025.pdf",
 "Kangankunde_FS_20240630.pdf": ASX + "2924-02822723-6A1213742", "Makuutu_DFS_20230319.pdf": ASX + "2924-02645488-6A1141519",
 "Araxa_MRE_20260810.pdf": ASX + "2924-03119805-6A1338057"}
PHAL_TABLES = """
[Interzona transcription of the RNS table images]
Table 5 Mineral Resource (JORC 2012), phosphogypsum stacks: Measured 16.0 Mt at 0.45% TREO (Stack A 10.8 Mt 0.44%, Stack B 5.2 Mt 0.47%); Indicated 15.2 Mt at 0.43% (Stack A 11.0, Stack B 3.9, rubble/mixed 0.4); Inferred 3.8 Mt at 0.41%; total 35.1 Mt at 0.44% TREO, NdPr oxides about 0.127%.
Table 6 Mineral Reserve: Proven 15.76 Mt at 0.446% TREO (70.2 kt TREO, 20.5 kt NdPr); Probable 14.47 Mt at 0.424% (61.4 kt TREO, 17.7 kt NdPr); total 30.23 Mt at 0.435% TREO, 0.126% NdPr, 131.6 kt TREO, 38.2 kt NdPr, 1.69 kt DyTb, 3.0 kt Y2O3.
"""
TARGET, OVERLAP = 900, 100


def text_of(d):
    path = f"{ROOT}/{d['file']}"
    if path.endswith(".txt"):
        return path, open(path, encoding="utf-8").read()
    if path.endswith(".html"):
        raw = open(path, encoding="utf-8", errors="replace").read()
        raw = re.sub(r"(?is)<(script|style)[^>]*>.*?</\1>", " ", raw)
        txt = html.unescape(re.sub(r"(?s)<[^>]+>", " ", raw))
        return path, "[page 1]\n" + re.sub(r"\s+", " ", txt) + PHAL_TABLES
    doc = fitz.open(path)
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
    c.execute("UPDATE core.projects SET occurrence_id = NULL, modified_by = NULL WHERE project_id = ANY(%s) AND modified_by = %s", (LINK_IF_NULL, TAG))
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
COMP, OCC, PRJ = {}, {}, {}
for k, (name, tick, exch) in SPEC["companies"].items():
    c.execute("INSERT INTO core.companies (name, ticker, exchange, company_type, primary_commodity_id, created_by) VALUES (%s,%s,%s,'MINING',%s,%s) RETURNING company_id", (name, tick, exch, REE, TAG))
    COMP["NEW:" + k] = c.fetchone()[0]
for k, (name, lat, lon, acc, com) in SPEC["occurrences"].items():
    c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, comments, is_active, created_by, created_date, position_accuracy)
                 SELECT %s, true, j.jurisdiction_id, ST_SetSRID(ST_MakePoint(%s, %s), 4326), 'FEASIBILITY', %s, true, %s, now(), %s
                 FROM core.jurisdictions j WHERE j.level = 'COUNTRY' AND j.name = %s RETURNING occurrence_id""",
              (name, lon, lat, com.replace("%%", "%"), TAG, acc, "United States" if k == "halleck" else "Uganda"))
    r = c.fetchone(); assert r, k
    OCC["NEW:" + k] = r[0]
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,'PRIMARY',true,%s)", (r[0], REE, TAG))
tot = [0, 0, 0]
for d in SPEC["docs"]:
    occ = OCC.get(d["occ"], d["occ"]); comp = COMP.get(d["comp"], d["comp"])
    if d["prj"] == "NEW":
        c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                     SELECT %s, %s, o.jurisdiction_id, %s, %s, o.geom, %s, o.occurrence_id, 'PROJECT', %s FROM core.occurrences o WHERE o.occurrence_id = %s RETURNING project_id""",
                  (comp, d["pname"], d["pstat"], REE, f"{d['company']}. Latest study: {d['title']} (library, loaded 11 Dec 2026).", TAG, occ))
        pid = c.fetchone()[0]
    elif str(d["prj"]).startswith("SAME:"):
        pid = PRJ[d["prj"][5:]]
    else:
        pid = d["prj"]
        if pid in LINK_IF_NULL:
            c.execute("UPDATE core.projects SET occurrence_id = %s, modified_by = %s, modified_date = now() WHERE project_id = %s AND occurrence_id IS NULL", (occ, TAG, pid))
    PRJ[d["file"]] = pid
    c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id = %s", (occ,)); jur = c.fetchone()[0]
    path, text = text_of(d)
    text = re.sub(r"[ \t]+", " ", text)
    label = re.sub(r"\s*\(.*$", "", d["title"])[:90]
    ch = chunks_of(text, label)
    if DRY:
        print(f"DRY {d['file'][:34]:34s} words={len(text.split()):6d} chunks={len(ch):3d} rows={len(d['rows'])} facts={len(d['facts'])} occ={occ} pid={pid} comp={comp}")
        tot[0] += len(ch); continue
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
                  (did, idx, pg, txt, len(txt.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", VERSION, comp, pid, occ, jur))
    for r in d["rows"]:
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                     grade, grade_unit, contained_metal, contained_metal_unit, competent_person, source_document_id, is_active, created_by)
                     VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s)""",
                  (occ, r["commodity_id"], r["class"], r["standard"], r["eff"] or d["pdate"], r["t"], r["tu"], r["grade"], r["gu"], r["cont"], r["cu"],
                   r["note"] + ("" if r["eff"] else " [effective date not stated; announcement date used]"), did, TAG))
    study = re.sub(r"\s*\(.*$", "", d["title"]) + f" ({d['pdate'][:7]})"
    for x in d["facts"]:
        c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit,
                     fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'HIGH')""",
                  (did, occ, pid, comp, x["type"], x["text"], x["value"], x["unit"], json.dumps({"study": study, "source": label, "loaded_by": TAG})))
    c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_data, extraction_confidence)
                 VALUES (%s,%s,%s,%s,'full_report_reference',%s,%s,'HIGH')""", (did, occ, pid, comp, URL[d["file"]], json.dumps({"study": study, "loaded_by": TAG})))
    g.commit(); tot[0] += len(ch); tot[1] += len(d["rows"]); tot[2] += len(d["facts"]) + 1
    print(f"OK doc {did} {d['file'][:34]}: {len(ch)} chunks, {len(d['rows'])} rows, {len(d['facts']) + 1} facts, project {pid}", flush=True)
if DRY: g.rollback()
print("TOTAL chunks", tot[0], "rows", tot[1], "facts", tot[2], "companies", COMP, "occurrences", OCC)
