"""Adds the rare-earth deposits named in the LREE and HREE internal syntheses (library docs 982 and 983, 13 Dec 2026) that are not yet in
core.occurrences, and appends the reported figures to existing occurrences that had none.

Provenance is weak (AI-assisted syntheses of GeoScienceWorld papers; citation markers lost), so, as for doc 450
(load_china_deposits_doc450.py): figures go ONLY into comments (not resource tables), status UNKNOWN, external_ids confidence LOW.
The syntheses give no coordinates: new points are district/county-level approximations (position_accuracy 'REGIONAL'), said so in comments.
Deposits whose database records already hold newer resource figures (Mt Weld, Bear Lodge, Nechalacho, Strange Lake, Kvanefjeld, Browns
Range, Dubbo, Kangankunde, Mountain Pass, Bayan Obo, Maoniuping) are left alone.

Usage: python load_ree_deposits_deepdive_20261213.py [--dry | --undo]
"""
import sys, psycopg2

DRY, UNDO = "--dry" in sys.argv, "--undo" in sys.argv
TAG = "migration_ree_deep_dives_20261213"
ENV = {}
for line in open(r"C:\Users\dean\claude_lithosurfer\lithosurfer-work\.env", encoding="utf-8"):
    if "=" in line and not line.startswith("#"):
        k, v = line.strip().split("=", 1); ENV[k] = v.strip().strip('"')

SRC = {982: "Internal summary - Light rare earth element (LREE) deposits", 983: "Internal summary - Heavy rare earth element (HREE) deposits"}
def src(doc): return (f"Literature compiled in library doc {doc} ({SRC[doc]}; AI-assisted synthesis of GeoScienceWorld papers, see its reference "
                      "list). Figures as reported there, NOT checked; not a code-compliant resource.")
APPROX = "Position: approximate (district/county level), the source gives no coordinates."
# name, country iso, lat, lon, district, style, commodity symbols (first = primary), reported figures, doc
NEW = [
    ("Kamthai", "IN", 25.85, 71.60, "Sarnu-Dandali alkaline complex, Barmer (Balotra) district, Rajasthan", "Carbonatite plug-hosted LREE (bastnasite, synchysite, carbocernaite, cerianite, ancylite, parisite)", ["LREE", "REE"], "about 4.91 Mt (basis unclear) at a weighted average 2.97% total LREE, maximum 17.31%", 982),
    ("Wufang", "CN", 23.43, 115.84, "Jieyang-Jiexi area, Guangdong", "Ion-adsorption clay REE (HREE type)", ["HREE", "REE"], "grade 0.099% REO; resources 115,241 t REO", 983),
    ("Mantoushan", "CN", 23.50, 115.90, "Jiexi-Jieyang area, Guangdong", "Ion-adsorption clay REE (HREE-dominated)", ["HREE", "REE"], "grade 0.074-0.119% REO", 983),
    ("Yangguling", "CN", 25.84, 116.36, "Changting county, Fujian", "Ion-adsorption clay REE (HREE-dominated)", ["HREE", "REE"], "grade 0.0364-0.0504% REO", 983),
    ("Fengtian", "CN", 24.81, 113.60, "Shaoguan area, Guangdong (as given in the source)", "Ion-adsorption clay REE (HREE-dominated)", ["HREE", "REE"], "no tonnage or grade reported", 983),
    ("Menghai", "CN", 21.96, 100.45, "Menghai county, Xishuangbanna, Yunnan (tropical)", "Ion-adsorption clay REE - newly discovered; upper LREE-enriched ore body over a lower HREE-enriched ore body in thick regolith", ["REE", "HREE"], "no tonnage or grade reported", 983),
    ("Khaldzan Burgei", "MN", 48.20, 91.90, "Khovd province, western Mongolia", "Alkaline (peralkaline granite) complex, Zr-Nb-REE", ["REE", "Zr", "Nb"], "no tonnage or grade reported; listed as an emerging HREE resource", 983),
    ("Yen Phu", "VN", 21.98, 104.50, "Van Yen district, Yen Bai province", "Xenotime-bearing carbonatite (relative HREE enrichment)", ["REE", "HREE"], "no tonnage or grade reported; listed as an emerging HREE resource", 983),
]
# existing occurrence id, name used in the source, reported figures, doc
ATTACH = [
    (1206225, "Zudong (Longnan)", "Y-dominated HREE ion-adsorption deposit, grade 0.0979-0.1072% REO; the Longnan-Xunwu-Xinfeng district (Jiangxi), the world's largest ion-adsorption REY district, has ore grades of 140-6,500 ppm REY (typically about 800 ppm)", 983),
    (1095119, "Charley Creek", "alluvial placer with monazite and xenotime, 805 Mt at 0.029% (about 290 ppm) TREO", 983),
    (1197824, "Lofdal", "swarm of about 100 carbonatite and phonolite dykes (0.5-5 m wide, up to 25 m thick, up to 5 km long) with xenotime, monazite, synchysite and thorite; estimated about 1,000 t Dy oxide", 983),
    (3760, "Siwana Ring Complex", "Neoproterozoic (c. 600 Ma) Malani peralkaline granite; HREE+Y abundances Gudanal (west) 0.33%, Bhatikhera 0.31%, Phulan 0.93%; REE minerals mostly under 20 microns (bastnasite, fergusonite, xenotime, monazite, REE silicates and clays)", 983),
    (3883, "Jammi carbonatite (Sokli complex)", "carbonatite veins with total REE 0.11-1.83% (LREE 0.11-1.81%, HREE 0.002-0.041%); monazite, ancylite-(Ce), bastnasite-(Ce)", 982),
    (577041, "Mercedes-Aceitillar district karst bauxites", "REY-enriched karst bauxites with 514-28,787 ppm REY (median 1,489 ppm), La-Nd up to 7,449 ppm; monazite, rhabdophane, bastnasite-group minerals and REY adsorbed on Al oxyhydroxides", 982),
]
MARK = " | Literature (library doc "

g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if UNDO:
    c.execute("DELETE FROM core.external_ids WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrence_commodities WHERE created_by = %s", (TAG,))
    c.execute("DELETE FROM core.occurrences WHERE created_by = %s", (TAG,))
    for oid, *_ in ATTACH:
        c.execute("UPDATE core.occurrences SET comments = split_part(comments, %s, 1), modified_by = NULL WHERE occurrence_id = %s AND modified_by = %s", (MARK + "98", oid, TAG))
    c.execute("DELETE FROM core.data_sources WHERE created_by = %s", (TAG,))
    g.commit(); print("undone"); sys.exit()
c.execute("SELECT count(*) FROM core.external_ids WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
c.execute("SELECT lower(commodity_name), commodity_id FROM core.commodities"); GN = dict(c.fetchall())
c.execute("SELECT iso_code, jurisdiction_id FROM core.jurisdictions WHERE level = 'COUNTRY'"); ISO = dict(c.fetchall())
for doc in (982, 983):
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, attribution_required, attribution_text, is_loaded, licence_status,
                 caveats, evidence_location, evidence_date, is_active, created_by) VALUES (%s,'Interzona.ai (compilation of published literature)',%s,
                 %s,true,%s,true,'Internal: facts (names, reported grades) from published papers; no third-party data licence involved. Loaded 2026-12-13.',
                 'AI-assisted synthesis with citation markers lost: figures in comments are as reported and NOT checked; not code-compliant resources; positions approximate; status UNKNOWN.',
                 %s,'2026-12-13',true,%s)""",
              (f"LIBRARY_DOC_{doc}", f"Rare-earth deposits named in library doc {doc} ({SRC[doc]})", f"Internal compilation; facts from published scientific papers (see doc {doc} reference list)",
               f"Source: published literature compiled in Interzona library doc {doc} ({SRC[doc]}).",
               "D:/CriticalMineralsDB/Documents/RAG/Ingest/" + ("LREE" if doc == 982 else "HREE") + "_DeepDive.pdf", TAG))
added = 0
for name, iso, lat, lon, district, style, comms, figs, doc in NEW:
    c.execute("""SELECT occurrence_id, name, round(ST_Distance(geog, ST_SetSRID(ST_MakePoint(%s,%s),4326)::geography)) FROM core.occurrences
                 WHERE is_active AND created_by <> %s AND name ILIKE %s""", (lon, lat, TAG, "%" + name + "%"))
    same = [r for r in c.fetchall() if r[2] < 300000]
    print(f"{name:16} same-name within 300 km: {same[:3]} -> {'SKIP' if same else 'ADD'}")
    if same: continue
    c.execute("""INSERT INTO core.occurrences (name, is_deposit, jurisdiction_id, geom, status, size_category, mineralization_style, geological_district,
                 comments, position_accuracy, is_active, created_by, created_date) VALUES (%s,true,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),'UNKNOWN','UNKNOWN',%s,%s,%s,'REGIONAL',true,%s,now())
                 RETURNING occurrence_id""", (name, ISO[iso], lon, lat, style, district, f"{district}. {style}. Reported: {figs}. {APPROX} {src(doc)}", TAG))
    oid = c.fetchone()[0]
    for i, cm in enumerate(comms):
        c.execute("INSERT INTO core.occurrence_commodities (occurrence_id, commodity_id, commodity_role, is_active, created_by) VALUES (%s,%s,%s,true,%s)",
                  (oid, GN[cm.lower()], "PRIMARY" if i == 0 else "SECONDARY", TAG))
    c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,%s,%s,'LOW',%s)",
              (oid, f"LIBRARY_DOC_{doc}", name, TAG))
    added += 1
for oid, sname, figs, doc in ATTACH:
    c.execute("""UPDATE core.occurrences SET comments = coalesce(comments, '') || %s, modified_by = %s, modified_date = now()
                 WHERE occurrence_id = %s AND coalesce(comments, '') NOT LIKE %s RETURNING name""",
              (f"{MARK}{doc}, as {sname}): {figs}; not checked.", TAG, oid, f"%library doc {doc}%"))
    r = c.fetchone(); print(f"ATTACH {oid} {r[0] if r else '(already)'} <- {sname}")
    c.execute("INSERT INTO core.external_ids (entity_type, entity_id, source_system, source_id, match_confidence, created_by) VALUES ('OCCURRENCE',%s,%s,%s,'LOW',%s)",
              (oid, f"LIBRARY_DOC_{doc}", sname, TAG))
if DRY:
    g.rollback(); print("DRY RUN - nothing written, would add", added)
else:
    g.commit(); print("added", added, "attached", len(ATTACH))
