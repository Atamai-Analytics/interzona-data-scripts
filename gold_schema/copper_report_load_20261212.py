"""Copper build-out 12 Dec 2026 (same method as ree_report_load_20261211.py): 29 primary company documents for 24 non-China copper
projects (user-approved download; files in D:/CriticalMineralsDB/Documents/RAG/Ingest/copper_20261212, EDGAR reports converted to text in txt/).
Figures were extracted to copper_report_spec_20261212.json (built by copper_report_spec_build_20261212.py; page-referenced; per-commodity rows
in the units each report states; project totals dropped where deposit rows exist).
Creates companies, new projects on existing occurrences (KSM uses existing project 3507), loads summary pages as library text (company
filings), resource rows and fs_ facts.
Usage: python -E -X utf8 copper_report_load_20261212.py [--dry | --undo]
"""
import os, re, sys, time, json, requests, psycopg2
import pymupdf
DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_copper_20261212"
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/copper_20261212"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"
SPEC = json.load(open(os.path.join(HERE, "copper_report_spec_20261212.json"), encoding="utf-8"))
CU = 1106
EDGAR = "https://www.sec.gov/Archives/edgar/data/"
ASXP = "https://announcements.asx.com.au/asxpdf/"
URL = {
 "Vicuna_PEA_20260216.pdf": "https://lundinmining.com/_resources/pdfs/technical_reports/technical_report_vicuna.pdf",
 "LosAzules_FS_NI43101_20250903.pdf": "https://www.mcewenmining.com/files/technical_reports/los_azules/McEwen_NI43-101_TR_Los_Azules_Nov_2025.pdf",
 "TacaTaca_TR_20251231.pdf": "https://www.first-quantum.com/wp-content/uploads/2026/02/Taca-Taca-Project-Technical-Report-2025-FINAL.pdf",
 "SantoDomingo_FS_NI43101_20240731.pdf": "https://capstonecopper.com/wp-content/uploads/2024/09/Santo-Domingo-NI-43-101-Tech-Report-Feasibility-Study.pdf",
 "Vizcachitas_PFS_NI43101_20230220.pdf": "https://losandescopper.com/site/assets/files/3685/techreport.pdf",
 "CostaFuego_PFS_ASX_20250327.pdf": "https://www.hotchili.net.au/UploadImages/faqs/Hot-Chili-Costa-Fuego-PFS.pdf",
 "Marimaca_DFS_release_20250825.pdf": "https://marimaca.com/wp-content/uploads/2026/07/News-Release_Marimaca-Oxide-Deposit-DFS_Final-for-Release-Clean-1.pdf",
 "Pebble_PEA_NI43101_20230821.pdf": "https://www.northerndynastyminerals.com/site/assets/files/5158/pebble-project-ni-43-101-technical-report-update-on-pea-2023-09-18.pdf",
 "KSM_PFS_PEA_NI43101_20220808.pdf": "https://ucarecdn.com/ebca9968-b874-4238-bd20-72bc9468c56d/1KSM20220808KSMPFSPEAFINALsml.pdf",
 "Cascabel_PFS_NI43101_20231231.pdf": "https://wp-solgold-2023.s3.ca-central-1.amazonaws.com/media/2024/03/CAPR2807_Cascabel_PFS-report_V20240309_v2.pdf",
 "Warintza_PFS_NI43101_20251101.pdf": "https://www.dropbox.com/scl/fi/6jrurhjtevdteyvc49erj/0724079-Solaris-Warintza-PFS-NI-43-101_SEDAR-Copy.pdf?rlkey=afiibbi9cmy0gj66h0nszzh1r&raw=1",
 "RekoDiq_FS_NI43101_20241231.pdf": "https://s25.q4cdn.com/322814910/files/doc_downloads/reko_diq/Barrick_RekoDiq_TechnicalReport_20241231.pdf",
 "Kharmagtai_PFS_ASX_20241014.pdf": ASXP + "20241014/pdf/0692nj3pj64qfz.pdf",
 "Kharmagtai_OreReserve_MRE_ASX_20241014.pdf": ASXP + "20241014/pdf/0692nl50xzm100.pdf",
 "Caravel_DFS_ASX_20261130.pdf": ASXP + "20261130/pdf/0777cybf11lpq7.pdf",
 "Hillside_OFS_ASX_20221214.pdf": ASXP + "20221214/pdf/45jsd0dnw5w6fq.pdf",
 "Hillside_MRE_OreReserve_ASX_20221214.pdf": ASXP + "20221214/pdf/45jsd4hzvc06mw.pdf",
 "Kalkaroo_PFS_ASX_20190618.pdf": ASXP + "20190618/pdf/445xm614yw5s9f.pdf",
 "Kalkaroo_MRE_OreReserve_clarification_ASX_20250326.pdf": ASXP + "20250326/pdf/06h0nd5jn9fc8w.pdf",
 "Havieron_FS_ASX_20251201.pdf": ASXP + "20251201/pdf/06sr0q38vp39yx.pdf",
 "Greatland_OreReserve_ASX_20260629.pdf": ASXP + "20260629/pdf/0713bb4p0gtp25.pdf",
 "Winu_RioTinto_MRE_ASX_20250220.pdf": ASXP + "20250220/pdf/06fq16g7kmd14s.pdf",
 "Motheo_MRE_OreReserve_ASX_20260826.pdf": ASXP + "20260826/pdf/0736tnfm0xzhhc.pdf",
 "Nifty_PFS_ASX_20241127.pdf": ASXP + "20241127/pdf/06by03h11j6k0q.pdf",
 "WhimCreek_DFS_update_ASX_20260224.pdf": ASXP + "20260224/pdf/06wnpkmpklc1k0.pdf",
 "CopperWorld_DFS_NI43101_20260930.htm": EDGAR + "0001322422/000106299326005519/exhibit99-1.htm",
 "Florence_TR_NI43101_20230315.htm": EDGAR + "878518/000106299323008376/exhibit99-1.htm",
 "SantaCruz_PFS_SK1300_20260923.htm": EDGAR + "1879016/000110465926109810/tm2625798d1_ex99-1.htm",
 "EvaCopper_TRS_SK1300_20260630.htm": EDGAR + "1023514/000162828026068459/evacopperproject-sxk1300tr.htm"}
# character ranges of txt/<name>.txt used as library text for the EDGAR reports (Section 1 summary; Florence also s15 reserves and s22 economics)
HTM_RANGES = {"CopperWorld_DFS_NI43101_20260930": [[46717, 117674]], "EvaCopper_TRS_SK1300_20260630": [[59304, 109324]],
              "Florence_TR_NI43101_20230315": [[1578, 12953], [300897, 314716], [424377, 432662]], "SantaCruz_PFS_SK1300_20260923": [[33062, 102425]]}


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
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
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
