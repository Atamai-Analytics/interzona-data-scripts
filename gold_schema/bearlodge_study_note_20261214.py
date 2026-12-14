"""Bear Lodge (project 3644, doc 766): state plainly that there is NO current economic study. The Feb 2024 S-K 1300 technical report
summary in the library is resource-only - it says the mineral resources do not have demonstrated economic viability and that no capital
costs have been estimated. The model ignored the app note alone (eval jill-ree-bearlodge), so the warning goes into the data: one
'Library note' chunk on doc 766 and a sentence on the project description. No fact rows.
Usage: python -E -X utf8 bearlodge_study_note_20261214.py [--undo]
"""
import os, re, sys, time, json, requests, psycopg2

UNDO = "--undo" in sys.argv
TAG = "claude_bearlodge_study_note_20261214"
DOC, PID, OCC, COMP = 766, 3644, 3801, 758
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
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

NOTE = ("[Library note - Bear Lodge study status, added 14 Dec 2026] There is NO current economic study (no PEA, PFS or feasibility study) "
        "for Rare Element Resources' Bear Lodge REE Project in the library. The latest technical report is the S-K 1300 Technical Report Summary "
        "of 29 Feb 2024 (Ore Reserves Engineering), which is RESOURCE ONLY: the Bull Hill oxide resource effective 31 Dec 2023 (Measured 2.04 Mt "
        "at 4.53% TREO, Indicated 3.98 Mt at 3.85%, M+I 6.02 Mt at 4.08%, Inferred 1.90 Mt at 3.61%, cut-off 2.18% TREO). The report states the "
        "mineral resources do not have demonstrated economic viability, no capital costs have been estimated and there is no Mineral Reserve. "
        "When asked about Bear Lodge resources, NPV, IRR or capex, say that no current economic study exists.")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM docs.document_chunks WHERE document_id = %s AND section_heading = 'Library note' AND content LIKE '[Library note - Bear Lodge%%'", (DOC,))
    c.execute("UPDATE core.projects SET description = split_part(description, ' STUDY STATUS:', 1), modified_by = NULL WHERE project_id = %s AND modified_by = %s", (PID, TAG))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM docs.document_chunks WHERE document_id = %s AND content LIKE '[Library note - Bear Lodge%%'", (DOC,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT max(chunk_index), max(jurisdiction_id) FROM docs.document_chunks WHERE document_id = %s", (DOC,)); idx, jur = c.fetchone()
v = embed([NOTE])[0]
c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding,
             embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, jurisdiction_id)
             VALUES (%s,'TECHNICAL_REPORT',%s,NULL,'Library note',%s,%s,%s::vector,'voyage-3-large','2026-10-08','BODY',%s,%s,%s,%s)""",
          (DOC, idx + 1, NOTE, len(NOTE.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", COMP, PID, OCC, jur))
c.execute("UPDATE core.projects SET description = description || ' STUDY STATUS: NO current economic study (no PEA/PFS/FS) - the 2024 S-K 1300 report is resource only, with no capital costs and no reserve; say so in any Bear Lodge answer.', modified_by = %s, modified_date = now() WHERE project_id = %s", (TAG, PID))
g.commit(); print("OK note chunk", idx + 1, "+ description")
