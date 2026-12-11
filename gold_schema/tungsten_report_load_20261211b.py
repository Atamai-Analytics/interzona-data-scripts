"""Tungsten build-out 11 Dec 2026, part 2: Pilot Mountain (Guardian Metal, S-K 1300 PFS TRS) and Mactung (Fireweed, NI 43-101 2023)
(user downloaded both). Same method and tag as part 1 (tungsten_report_load_20261211.py), so its --undo also removes these.
New project for Pilot Mountain (occurrence 337056, the Pilot Mountains site east of Mina, Nevada); Mactung uses project 3529.

Part 1 notes: -> interzona_cm (tag claude_report_summaries_tungsten_20261211).

Non-China tungsten projects at study stage or later (after the Jill Cooper review showed the tungsten pipeline answer was thin).
For each downloaded company disclosure (ASX releases, NI 43-101 technical report, annual reports / AIF - company filings, so the
summary unit is kept as text like the earlier report-summary batches): one docs.documents row with ~900-word chunks embedded
with voyage-3-large; core.resource_estimates rows (one per class, as reported, never summed); docs.extracted_facts fs_* study
economics (new fact types: fs_mining_cost = mining cost per tonne, fs_opex_per_t = site operating cost per tonne, fs_npv_pretax_5pct)
and a full_report_reference per document. Every figure below was read from the PDF page given in the note (not from search snippets).
Also: links projects 749/750/752/754/756 to their occurrences, re-points project 753 (Mt Mulgine) from the molybdenite export
occurrence to Mulgine Trench, sets Watershed project status DEVELOPMENT, and adds a Sangdong project (Almonty) so its facts can be
queried by project_id like the others.
Source files: D:/CriticalMineralsDB/Documents/RAG/Ingest/tungsten_20261211/ (downloaded 11 Dec 2026 with the user's OK).
Usage: python -E -P tungsten_report_load_20261211.py [--dry]      undo: --undo (deletes the tag's rows, restores project links)
"""
import os, re, sys, time, json, requests, psycopg2
import fitz   # pymupdf

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "claude_report_summaries_tungsten_20261211"
ROOT = "D:/CriticalMineralsDB/Documents/RAG/Ingest/tungsten_20261211"
HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for f in (os.path.join(HERE, "..", ".env"), r"C:\Users\dean\critical-minerals-ai\.env.local"):
    for l in open(f, encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); ENV.setdefault(k.strip(), v.strip().strip('"').strip("'"))
TARGET, OVERLAP, VERSION = 900, 100, "2026-10-08"
JORC, NI = "JORC 2012", "NI 43-101 (CIM 2014)"
W, SN = 1103, 1097
SANGDONG = "NEW_SANGDONG"     # replaced by the new project id at load time


PILOT = "NEW_PILOT"
P = [
 ("pilot_trs", "25173-Guardian-Pilot-Mountain-S-K-1300-TRS-Rev-0.pdf", [(15, 41), (216, 228)], PILOT, 337056, None,
  "Samuel Engineering / RESPEC / NewFields for Guardian Metal Resources - Pilot Mountain Tungsten Project S-K 1300 Technical Report Summary, Pre-Feasibility Study, Nevada (reserves effective 15 Jun 2026): Section 1 Executive Summary and Section 19 economics",
  "S-K 1300 Technical Report Summary (PFS)", "2026-08-01", "https://guardianmetalresources.com/wp-content/uploads/2026/08/25173-Guardian-Pilot-Mountain-S-K-1300-TRS-Rev-0.pdf", "Pilot Mountain PFS 2026",
  [(None, W, "Indicated", "S-K 1300", "2026-05-26", 9.978, 0.189, "% WO3", 18.9, "kt WO3", "Desert Scheelite deposit, 0.04% WO3 cut-off, inclusive of reserves; 11.39 g/t Ag, 0.30% Zn; RESPEC (Table 1.1, p21)"),
   (None, W, "Inferred", "S-K 1300", "2026-05-26", 1.933, 0.158, "% WO3", 3.0, "kt WO3", "Desert Scheelite (Table 1.1, p21)"),
   (None, W, "Indicated", "S-K 1300", "2026-05-26", 2.158, 0.127, "% WO3", 2.7, "kt WO3", "Garnet deposit, 0.04% WO3 cut-off, inclusive of reserves (Table 1.2, p22); project Indicated total 12.136 Mt at 0.178% (p15)"),
   (None, W, "Inferred", "S-K 1300", "2026-05-26", 0.364, 0.11, "% WO3", 0.4, "kt WO3", "Garnet deposit (Table 1.2, p22)"),
   (None, W, "Probable", "S-K 1300", "2026-06-15", 11.822, 0.171, "% WO3", 20.275, "kt WO3", "Desert Scheelite + Garnet open pits, 0.040% WO3 cut-off, point of reference the crusher; RESPEC (p15, p24)")],
  [("fs_npv_posttax_8pct", 660.3, "US$M", "After-tax NPV8 at base price US$197,300/t WO3 (US$1,973/mtu); at the 12 Jun 2026 spot US$304,000/t: US$1,366M, IRR 101.6% (p39-40)"),
   ("fs_irr_posttax", 59.6, "%", "After-tax project IRR; payback 12 months (p39-40)"),
   ("fs_initial_capex", 288.7, "US$M", "Initial capital incl. 15% contingency (US$37.7M) and US$34.3M pre-production mining; sustaining US$33.9M, closure US$22.3M (p37, p39)"),
   ("fs_sustaining_capex", 33.9, "US$M", "Sustaining capital (p39)"),
   ("fs_mine_life", 8, "years", "Mine and operating life 8 years (Table 19.1); about 7.5 years of mining; 4,000 t/d open pit, flotation concentrate (p25, p217)"),
   ("fs_price_assumption", 1973, "US$/mtu WO3", "Base case US$197,300 per tonne WO3 (= US$1,973/mtu) (p39-40)"),
   ("fs_mining_cost", 48.16, "US$/t ore", "LOM mining cost per tonne of mineralized material (US$357.70/mtu); contractor mining (Table 1.8, p37)"),
   ("fs_opex_per_t", 79.25, "US$/t ore", "LOM operating cost per tonne (mining 48.16, processing 24.86, G&A 6.23); US$588.64/mtu; LOM opex US$936.9M (Table 1.8, p37)")]),
 ("mactung_tr", "fwz43101f1jul28-1.pdf", [(10, 18), (128, 131)], 3529, 1269829, 610,
  "Garth Kirkham (Kirkham Geosystems) for Fireweed Metals - NI 43-101 Technical Report, Mactung Project, Yukon (effective 28 Jul 2023): Section 1 Summary and Sections 25-26",
  "NI 43-101 Technical Report (summary sections)", "2023-07-28", "https://fireweedmetals.com/wp-content/uploads/2024/01/fwz43101f1jul28-1.pdf", "Mactung TR 2023",
  [(None, W, "Indicated", NI, "2023-07-28", 41.487, 0.73, "% WO3", 30.156, "Mmtu WO3", "Open pit 29.32 Mt at 0.59% (0.25% cut-off) + underground 12.17 Mt at 1.05% (0.50% cut-off); Cu and Au by-products; no reserve, no economic study (FS under way, due 2027) (Table 1-2, p15)"),
   (None, W, "Inferred", NI, "2023-07-28", 12.247, 0.59, "% WO3", 7.205, "Mmtu WO3", "Open pit 9.43 Mt at 0.55% + underground 2.82 Mt at 0.73% (Table 1-2, p15)")],
  []),
]


def study_name(title):
    study = re.sub(r"\s*:.*$", "", title)
    if not re.search(r"\b(19|20)\d\d\b", study):
        m = re.search(r"\b\d{1,2} [A-Z][a-z]{2,8} (19|20)\d\d\b|\b[A-Z][a-z]{2,8} (19|20)\d\d\b|\b(19|20)\d\d\b", title)
        if m: study += f" ({m.group(0)})"
    return study


def text_of(key, fname, pages):
    path = f"{ROOT}/{fname}"
    if fname.endswith(".txt"):
        return path, open(path, encoding="utf-8").read()
    d = fitz.open(path)
    ranges = [pages] if isinstance(pages, tuple) else pages
    out = []
    for a, b in ranges:
        for i in range(a - 1, min(b, d.page_count)):
            out.append(f"[page {i + 1}]\n{d[i].get_text()}")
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
c.execute("SELECT count(*) FROM docs.documents WHERE created_by = %s AND title ILIKE '%%Pilot Mountain%%'", (TAG,))
assert c.fetchone()[0] == 0 or DRY, "part 2 already loaded"
SANGDONG = None
if not DRY:
    c.execute("""INSERT INTO core.projects (company_id, name, jurisdiction_id, status, primary_commodity_id, geom, description, occurrence_id, asset_type, created_by)
                 SELECT NULL, 'Pilot Mountain Tungsten Project (Guardian Metal Resources)', o.jurisdiction_id, 'DEVELOPMENT', 1103, o.geom,
                 'Guardian Metal Resources plc (LON: GMET, NYSE American: GMTL), 100%% via BFM Resources. Open-pit scheelite project (Desert Scheelite + Garnet), Mineral County, Nevada; S-K 1300 PFS 2026, Probable reserve 11.8 Mt at 0.171%% WO3.',
                 o.occurrence_id, 'PROJECT', %s FROM core.occurrences o WHERE o.occurrence_id = 337056 RETURNING project_id""", (TAG,))
    sang = c.fetchone()[0]
else:
    sang = -1
tot_c = tot_r = tot_f = 0
for key, fname, pages, pid, occ, comp, title, dtype, pdate, url, label, res, facts in P:
    if pid == PILOT: pid = sang
    jur = None
    if occ:
        c.execute("SELECT jurisdiction_id FROM core.occurrences WHERE occurrence_id = %s", (occ,)); jur = c.fetchone()[0]
    path, text = text_of(key, fname, pages)
    text = re.sub(r"[ \t]+", " ", text)
    ch = chunks_of(text, label)
    assert len(dtype) <= 50, dtype
    for r in res: assert len(r[7] or "") <= 20 and len(r[9] or "") <= 20, r
    if DRY:
        print(f"DRY {key:16s} words={len(text.split()):6d} chunks={len(ch):3d} res={len(res)} facts={len(facts)} occ={occ} pid={pid}"); tot_c += len(ch); continue
    vecs = []
    for i in range(0, len(ch), 16):
        vecs += embed([x[1] for x in ch[i:i + 16]]); time.sleep(0.2)
    c.execute("""INSERT INTO docs.documents (title, domain, document_type, company_id, project_id, occurrence_id, jurisdiction_id, publication_date, source_url,
                 file_path, page_count, language, is_active, created_by) VALUES (%s,'TECHNICAL_REPORT',%s,%s,%s,%s,%s,%s,%s,%s,NULL,'en',true,%s) RETURNING document_id""",
              (title, dtype, comp, pid, occ, jur, pdate, url, path.replace("/", "\\"), TAG))
    did = c.fetchone()[0]
    for idx, ((pg, txt), v) in enumerate(zip(ch, vecs)):
        c.execute("""INSERT INTO docs.document_chunks (document_id, domain, chunk_index, page_number, section_heading, content, token_count, embedding,
                     embedding_model, embedding_version, section_type, company_id, project_id, occurrence_id, jurisdiction_id)
                     VALUES (%s,'TECHNICAL_REPORT',%s,%s,NULL,%s,%s,%s::vector,'voyage-3-large',%s,'BODY',%s,%s,%s,%s)""",
                  (did, idx, pg, txt, len(txt.split()), "[" + ",".join(f"{x:.6f}" for x in v) + "]", VERSION, comp, pid, occ, jur))
    for (rocc, cid, cls, std, eff, t, gr, gu, cm, cmu, note) in res:
        c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                     grade, grade_unit, contained_metal, contained_metal_unit, competent_person, source_document_id, is_active, created_by)
                     VALUES (%s,%s,%s,%s,%s,%s,'Mt',%s,%s,%s,%s,%s,%s,true,%s)""", (rocc or occ, cid, cls, std, eff, t, gr, gu, cm, cmu, note, did, TAG))
        tot_r += 1
    study = study_name(title)
    for (ft, num, unit, txt) in facts:
        c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_value_numeric, fact_value_unit,
                     fact_data, extraction_confidence) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,'HIGH')""",
                  (did, occ, pid, comp, ft, txt, num, unit, json.dumps({"study": study, "source": label, "loaded_by": TAG})))
        tot_f += 1
    c.execute("""INSERT INTO docs.extracted_facts (document_id, occurrence_id, project_id, company_id, fact_type, fact_value_text, fact_data, extraction_confidence)
                 VALUES (%s,%s,%s,%s,'full_report_reference',%s,%s,'HIGH')""", (did, occ, pid, comp, url, json.dumps({"study": study, "loaded_by": TAG})))
    tot_f += 1
    g.commit(); tot_c += len(ch)
    print(f"OK doc {did} {key}: {len(ch)} chunks, {len(res)} resource rows, {len(facts) + 1} facts", flush=True)
print("TOTAL chunks", tot_c, "resource rows", tot_r, "facts", tot_f, "pilot mountain project", sang)
g.close()
