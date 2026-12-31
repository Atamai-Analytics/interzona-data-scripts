"""Print what the assistant's document search returns (docs.hybrid_search, 5 results, 2 per document) for the questions in a text file, one per line.
Usage: python -X utf8 check_library_search.py <questions.txt>"""
import sys, requests, psycopg2
from rag_ingest_manifest import ENV
Q = [x.strip() for x in open(sys.argv[1], encoding="utf-8") if x.strip()]
r = requests.post("https://api.voyageai.com/v1/embeddings", headers={"Authorization": f"Bearer {ENV['VOYAGE_API_KEY']}"}, json={"input": Q, "model": "voyage-3-large", "input_type": "query"}, timeout=60); r.raise_for_status()
c = psycopg2.connect(host=ENV["PGHOST"], port=ENV["PGPORT"], dbname=ENV["PGDATABASE"], user=ENV["PGUSER_WRITE"], password=ENV["PGPASSWORD_WRITE"]); c.set_session(readonly=True); k = c.cursor()
for q, d in zip(Q, r.json()["data"]):
    k.execute("""SELECT s.document_id, s.page_number, (SELECT left(title, 110) FROM docs.documents d WHERE d.document_id = s.document_id) FROM docs.hybrid_search(%s, %s::vector, NULL, NULL, NULL, NULL, NULL, NULL,
                 ARRAY['DISCLAIMER','TABLE_OF_CONTENTS','GLOSSARY','LEGAL','HEADER_FOOTER','REFERENCES']::varchar[], 150, 5, 2) s""", (q, "[" + ",".join(map(str, d["embedding"])) + "]"))
    print("##", q); [print("  ", *x) for x in k.fetchall()]
