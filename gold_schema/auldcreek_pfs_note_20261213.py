"""Auld Creek (project 3928, doc 980): record that the June 2026 PEA is superseded by Rua Gold's Pre-Feasibility Study (mid-Nov 2026), which
returned a NEGATIVE after-tax NPV5 of US$30.5M. The PFS report itself is not in the library; figures are from press coverage of Rua's release
(The Deep Dive, 17 Nov 2026; The Northern Miner) - Rua's own release was not found online on 13 Dec 2026. Adds one 'Library note' chunk to doc
980, one fs_superseded_by fact and a sentence on the project description.
Usage: python -E -X utf8 auldcreek_pfs_note_20261213.py [--undo]
"""
import os, re, sys, time, json, requests, psycopg2

UNDO = "--undo" in sys.argv
TAG = "claude_auldcreek_pfs_note_20261213"
DOC, PID, OCC, COMP = 980, 3928, 1423512, 919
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

NOTE = ("[Library note - Auld Creek study status, added 13 Dec 2026] The June 2026 Preliminary Economic Assessment (PEA) in this document "
        "(after-tax NPV5 about US$42M, IRR about 17%) is SUPERSEDED. Rua Gold's Pre-Feasibility Study (PFS) for Auld Creek, released in "
        "mid-November 2026, returned a NEGATIVE after-tax NPV of about -US$30.5M at a 5% discount rate (IRR and payback not meaningful), "
        "even at higher prices (gold US$3,700/oz, antimony US$26,000/t). The main cause was lower antimony recovery (about 54%, gold about 95%). "
        "PFS outline: about 1.33 Mt at 2.56 g/t AuEq, 5.6-year mine life, about 78,800 oz gold and 4,350 t antimony recovered, pre-production "
        "capital about US$133.5M (US$62.0M process plant), cash cost about US$2,048/oz and all-in cost about US$2,435/oz; no Mineral Reserve "
        "declared. Further metallurgical work and a study adding the nearby Globe Progress deposit (from Q1 2027) are planned. Source: press "
        "coverage of Rua Gold's release (The Deep Dive, 17 Nov 2026; The Northern Miner); the PFS report itself is not in the library.")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM docs.document_chunks WHERE document_id = %s AND section_heading = 'Library note' AND content LIKE '[Library note - Auld Creek%%'", (DOC,))
    c.execute("DELETE FROM docs.extracted_facts WHERE fact_data->>'loaded_by' = %s", (TAG,))
    c.execute("UPDATE core.projects SET description = split_part(description, ' UPDATE Nov 2026:', 1) WHERE project_id = %s", (PID,))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM docs.extracted_facts WHERE fact_data->>'loaded_by' = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT max(chunk_index), max(jurisdiction_id) FROM docs.document_chunks WHERE document_id = %s", (DOC,)); idx, jur = c.fetchone()
v = embed([NOTE])[0]
c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding,
             embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, jurisdiction_id)
             VALUES (%s,'TECHNICAL_REPORT',%s,NULL,'Library note',%s,%s,%s::vector,'voyage-3-large','2026-10-08','BODY',%s,%s,%s,%s)""",
          (DOC, idx + 1, NOTE, len(NOTE.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", COMP, PID, OCC, jur))
c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit,
             fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,'fs_superseded_by',%s,-30.5,'US$M',%s,'MEDIUM')""",
          (DOC, OCC, PID, COMP, NOTE[NOTE.index("The June"):],
           json.dumps({"study": "Rua Gold - Auld Creek Pre-Feasibility Study (2026-11), press-reported", "supersedes": "PEA (2026-06), doc 980",
                       "sources": ["https://thedeepdive.ca/rua-golds-auld-creek-pfs-returns-negative-us30-5-million-npv-at-us3700-gold/", "https://www.northernminer.com/?p=1003897970"],
                       "loaded_by": TAG})))
c.execute("UPDATE core.projects SET description = description || ' UPDATE Nov 2026: PEA SUPERSEDED by the PFS (after-tax NPV5 about -US$30.5M, negative; antimony recovery ~54%%; no reserve) - PFS report not in library.' WHERE project_id = %s", (PID,))
g.commit(); print("OK note chunk", idx + 1, "+ fact + description")
