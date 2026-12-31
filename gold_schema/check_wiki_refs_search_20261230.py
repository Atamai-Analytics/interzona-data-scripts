"""Before/after check of the assistant's document search (docs.hybrid_search, 5 results, 2 per document) for the 30 Dec 2026 USGS PP 1802 batch.
Usage: python -X utf8 check_wiki_refs_search_20261230.py <out.json> [<before.json>]"""
import json, sys, requests, psycopg2
from rag_ingest_manifest import ENV
BG = ["what is gallium and what is it used for", "types of cobalt deposits", "how does graphite form geologically", "lithium in caldera clay deposits McDermitt", "lithium pegmatites in Argentina", "rhenium in porphyry copper deposits",
      "largest tin deposits grade and tonnage", "zirconium and hafnium uses and deposits", "tellurium sources and by-product recovery", "beryllium deposit types Spor Mountain", "vanadium deposit types", "fluorspar districts of the world", "environmental impact of mining critical minerals", "platinum group element layered intrusions"]
NOW = ["latest world lithium production 2025", "current US net import reliance for graphite", "China export controls on gallium and germanium", "DRC cobalt export quota", "US final 2025 critical minerals list", "antimony price and supply 2026",
       "rare earth processing outside China", "tungsten projects under development", "lithium feasibility study capital cost", "manganese world mine production and reserves"]
Q = BG + NOW
r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {ENV['VOYAGE_API_KEY']}"}, json={"input": Q, "model": "voyage-3-large", "input_type": "query"}, timeout=60); r.raise_for_status()
c = psycopg2.connect(host=ENV["PGHOST"], port=ENV["PGPORT"], dbname=ENV["PGDATABASE"], user=ENV["PGUSER_WRITE"], password=ENV["PGPASSWORD_WRITE"]); c.set_session(readonly=True); k = c.cursor()
old = json.load(open(sys.argv[2], encoding="utf-8")) if len(sys.argv) > 2 else {}; out = {}
for q, d in zip(Q, r.json()["data"]):
    k.execute("""SELECT s.document_id, (SELECT created_by FROM docs.documents d WHERE d.document_id = s.document_id), (SELECT left(title, 78) FROM docs.documents d WHERE d.document_id = s.document_id), s.page_number
                 FROM docs.hybrid_search(%s, %s::vector, NULL, NULL, NULL, NULL, NULL, NULL, ARRAY['DISCLAIMER','TABLE_OF_CONTENTS','GLOSSARY','LEGAL','HEADER_FOOTER','REFERENCES']::varchar[], 150, 5, 2) s""", (q, "[" + ",".join(map(str, d["embedding"])) + "]"))
    out[q] = [[int(a), b == "claude_wiki_refs_20261230", t, p] for a, b, t, p in k.fetchall()]
    if old:
        new = [x for x in out[q] if x[1]]; lost = [x for x in old[q] if x[0] not in {y[0] for y in out[q]}]
        print(("BACKGROUND " if q in BG else "CURRENT    ") + q, f"| new {len(new)}/5 {[x[2][-60:] if False else (x[0], x[3]) for x in new]}", "| first:", out[q][0][0], "| pushed out:", [(x[0], x[2][:55]) for x in lost])
json.dump(out, open(sys.argv[1], "w", encoding="utf-8"), ensure_ascii=False, indent=1); print(len(out), "questions saved")
