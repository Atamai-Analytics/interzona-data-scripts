"""Build-out loader (generic, from 14 Dec 2026; same method as tin_report_load_20261213.py and the earlier per-commodity copies): loads the
primary company documents of one build-out from a spec JSON built by that build-out's spec builder (see report_spec_build_TEMPLATE.py):
library documents + chunks (Voyage voyage-3-large), resource rows, fs_ study facts, full_report_reference, new occurrences / companies /
projects, operating figures appended to the text - and PROJECT NOTES: each spec document may carry "notes": [{"kind", "note"}] (kinds in
project_notes_lib.KINDS), written to core.project_notes for that document's project with the document as source. Do NOT add per-project
paragraphs to the app note any more; it keeps only general rules for the commodity (units, commodity ids, how to read rows).
Usage: python -E -X utf8 report_load.py --spec <spec.json> --root <download folder> --tag <created_by tag> --date "<loaded date text>" [--dry | --undo]
"""
import os, re, sys, time, json, argparse, requests, psycopg2
import pymupdf
from project_notes_lib import check_notes, insert_notes, undo_notes
ap = argparse.ArgumentParser()
ap.add_argument("--spec", required=True); ap.add_argument("--root", required=True); ap.add_argument("--tag", required=True)
ap.add_argument("--date", default=""); ap.add_argument("--dry", action="store_true"); ap.add_argument("--undo", action="store_true")
A = ap.parse_args()
DRY, UNDO, TAG, ROOT = A.dry, A.undo, A.tag, A.root.rstrip("/\\")
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"
SPEC = json.load(open(A.spec, encoding="utf-8"))
URL = dict(l.split(None, 1) for l in open(f"{ROOT}/_source_urls.txt", encoding="utf-8").read().split("\n") if l.strip())
URL = {k: v.strip() for k, v in URL.items()}
NOTES = sum(check_notes(d.get("notes"), d["file"]) for d in SPEC["docs"])


def text_of(d):
    path = f"{ROOT}/{d['file']}"
    if path.endswith(".txt"):
        return path, "[page 1]\n" + open(path, encoding="utf-8").read()
    if path.endswith(".htm"):
        name = d["file"][:-4]
        s = open(f"{ROOT}/txt/{name}.txt", encoding="utf-8").read()
        return path, "[page 1]\n" + "\n[...]\n".join(s[a:b] for a, b in d["char_ranges"])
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
    print("notes removed", undo_notes(c, TAG))
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by' = %s", (TAG,))
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM docs.document_chunks WHERE document_id IN (SELECT document_id FROM docs.documents WHERE created_by = %s)", (TAG,))
    c.execute("DELETE FROM docs.documents WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.projects WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.companies WHERE created_by = %s", (TAG,))
    c.execute("UPDATE core.projects SET occurrence_id = NULL, modified_by = NULL WHERE modified_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
COMP, PRJ, OCC = {}, {}, {}
for k, (name, lat, lon, acc, country, com, ocid) in SPEC["occurrences"].items():
    c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, comments, is_active, created_by, created_date, position_accuracy)
                 SELECT %s, true, j.jurisdiction_id, ST_SetSRID(ST_MakePoint(%s, %s), 4326), 'FEASIBILITY', %s, true, %s, now(), %s
                 FROM core.jurisdictions j WHERE j.level = 'COUNTRY' AND j.name = %s RETURNING occurrence_id""", (name, lon, lat, com, TAG, acc, country))
    r = c.fetchone(); assert r, k
    OCC["NEW:" + k] = r[0]
    c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,'PRIMARY',true,%s)", (r[0], ocid, TAG))
for k, (name, tick, exch, GR) in SPEC["companies"].items():
    c.execute("INSERT INTO core.companies (name, ticker, exchange, company_type, primary_commodity_id, created_by) VALUES (%s,%s,%s,'MINING',%s,%s) RETURNING company_id",
              (name, tick, exch, GR, TAG))
    COMP["NEW:" + k] = c.fetchone()[0]
tot = [0, 0, 0]
for d in SPEC["docs"]:
    occ = OCC.get(d["occ"], d["occ"]); comp = COMP.get(d["comp"], d["comp"])
    if d["prj"] == "NEW":
        c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                     SELECT %s, %s, o.jurisdiction_id, %s, %s, o.geom, %s, o.occurrence_id, 'PROJECT', %s FROM core.occurrences o WHERE o.occurrence_id = %s RETURNING project_id""",
                  (comp, d["pname"], d["pstat"], d["pcom"], f"{d['company']}. Latest report in library: {d['title']}" + (f" (loaded {A.date})." if A.date else "."), TAG, occ))
        pid = c.fetchone()[0]
    elif str(d["prj"]).startswith("SAME:"):
        pid = PRJ[d["prj"][5:]]
    else:
        pid = d["prj"]
    PRJ[d.get("key", d["file"])] = pid
    if not DRY: c.execute("UPDATE core.projects SET occurrence_id = %s, modified_by = %s, modified_date = now() WHERE project_id = %s AND occurrence_id IS NULL", (occ, TAG, pid))
    c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id = %s", (occ,)); jur = c.fetchone()[0]
    path, text = text_of(d)
    if d.get("operating"):
        text += "\n[page 1]\nFigures reported in this document (operating results and guidance; period as stated; page references to the source):\n" + "\n".join(
            f"- {x.get('period') or ''} {x.get('metric')}: {x.get('value')} {x.get('unit') or ''} - {x.get('text') or ''} (p{x.get('page')})" for x in d["operating"])
    text = re.sub(r"[ \t]+", " ", text.replace("\x00", ""))
    label = re.sub(r"\s*\(.*$", "", d["title"])[:90]
    ch = chunks_of(text, label)
    if DRY:
        print(f"DRY {d['file'][:40]:40s} words={len(text.split()):6d} chunks={len(ch):3d} rows={len(d['rows']):3d} facts={len(d['facts']):2d} notes={len(d.get('notes') or []):2d} occ={occ} pid={pid} comp={comp}")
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
    nn = insert_notes(c, pid, d.get("notes"), did, TAG)
    g.commit(); tot[0] += len(ch); tot[1] += len(d["rows"]); tot[2] += len(d["facts"]) + 1
    print(f"OK doc {did} {d['file'][:40]}: {len(ch)} chunks, {len(d['rows'])} rows, {len(d['facts']) + 1} facts, {nn} notes, project {pid}", flush=True)
if DRY: g.rollback()
print("TOTAL chunks", tot[0], "rows", tot[1], "facts", tot[2], "notes", NOTES, "companies", COMP)
