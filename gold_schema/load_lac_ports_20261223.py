"""Mineral-exporting ports of Latin America and the Caribbean -> interzona_cm, tied to the mines that feed them (23 Dec 2026).

Baker, Bleiwas and Goonan, 2016, https://doi.org/10.5066/F7BZ6460 (USGS data release, no use constraints; U.S. public domain); 74 ports, 230 port x product rows, period 2010-2016.
  core.export_ports             one row per port
  markets.port_exports          one row per port and exported product: tonnage, destinations and feed source as published, plus parsed values
  markets.port_export_sources   the mines / plants / projects named as feed source, matched by hand to our records (FEEDS below)
build_knowledge_graph.py turns these into port nodes and edges (kg_nodes_ports, kg_edges_ports).
Tonnages: the metadata gives no unit. They are thousand metric tons (Cerrejon coal 32,000 = 32 Mt a year); entries that cannot be are flagged in value_note and get no number.
  python load_lac_ports_20261223.py --dry | (none) | --undo
"""
import csv, re, sys
from psycopg2.extras import execute_values
from load_gbase_grids_20261222 import connect
sys.stdout.reconfigure(encoding="utf-8")
CSVF = "D:/CriticalMineralsDB/USA/DATA_GOV/58093603e4b0f497e78f3f31.csv"; TAG = "lac_ports_20261223"; SRC = "USGS_LAC_PORTS_2016"
TABLES = ["markets.port_export_sources", "markets.port_exports", "core.export_ports"]
CREDIT = "Baker, M.S., Bleiwas, D.I., and Goonan, T.G., 2016, U.S. Geological Survey data release, https://doi.org/10.5066/F7BZ6460"

DDL = """
CREATE TABLE core.export_ports (port_id text PRIMARY KEY, name text NOT NULL, country_iso3 char(3) NOT NULL, country_name text NOT NULL, admin1 text, owner_operator text, world_port_index text, in_world_port_index boolean NOT NULL,
  lat double precision NOT NULL, lon double precision NOT NULL, geom geometry(Point,4326) NOT NULL, position_suspect boolean NOT NULL DEFAULT false, position_note text, source_facility_id text NOT NULL, source_system text NOT NULL, created_by text NOT NULL);
CREATE INDEX ON core.export_ports USING gist (geom);
COMMENT ON TABLE core.export_ports IS '74 ports that export minerals from Latin America and the Caribbean (15 countries), USGS 2016, period 2010-2016. Positions as published; position_suspect marks those that look wrong. What each port ships: markets.port_exports. Other regions are NOT covered: say so instead of implying a country has no ports.';
CREATE TABLE markets.port_exports (export_id text PRIMARY KEY, port_id text NOT NULL REFERENCES core.export_ports, mineral text, commodity text NOT NULL, product_form text, tonnage_text text, tonnage_kt numeric, tonnage_basis text, value_note text,
  destinations text, destination_iso3 text[] NOT NULL, feed_source text, source_ids text, source_system text NOT NULL, created_by text NOT NULL);
CREATE INDEX ON markets.port_exports (port_id); CREATE INDEX ON markets.port_exports (mineral);
COMMENT ON TABLE markets.port_exports IS 'Mineral products shipped through each port in core.export_ports. tonnage_kt = estimated annual thousand metric tons, a single estimate for about 2010-2016: always give the period, it is not current. tonnage_text as published; value_note explains entries whose unit cannot be right (tonnage_kt empty). Do not add concentrate and metal, or gross and contained tonnages. mineral = knowledge-graph mineral key. destination_iso3 lists only named countries (regions such as Asia stay in destinations). feed_source as published; matched mines: markets.port_export_sources.';
CREATE TABLE markets.port_export_sources (link_id serial PRIMARY KEY, export_id text NOT NULL REFERENCES markets.port_exports, feed_name text NOT NULL, occurrence_id bigint REFERENCES core.occurrences(occurrence_id), project_id bigint, link_basis text NOT NULL, distance_km numeric, note text, created_by text NOT NULL,
  CHECK (link_basis = 'not_linked' OR num_nonnulls(occurrence_id, project_id) = 1));
CREATE INDEX ON markets.port_export_sources (export_id); CREATE INDEX ON markets.port_export_sources (occurrence_id); CREATE INDEX ON markets.port_export_sources (project_id);
COMMENT ON TABLE markets.port_export_sources IS 'Which mine, plant or project feeds a port product. link_basis: named = USGS names it; group = USGS names a company or mine group and this is one of its operations; inferred = USGS says only local or domestic and this is the operation behind it (Interzona inference, say so); not_linked = named by USGS but no reliable record, or the statement contradicts itself (note). distance_km = straight line port to site. Period 2010-2016.';
"""
SUSPECT = {"Ventanas": "Published longitude -70.485 is about 90 km inland; Ventanas lies on the coast near -71.485 (likely a typing error).",
           "Guaiba Island": "Placed in Rio Grande do Sul; the MBR/Vale Guaiba Island iron ore terminal is in Sepetiba Bay, Rio de Janeiro state, close to the point given for Sepetiba (Itaguai).",
           "Puerto Morro Redondo": "Longitude -114.10 is near Guerrero Negro; Morro Redondo is on Cedros Island, about 100 km further west.",
           "Sociedad Portuaria Río Córdoba": "Placed at Santa Marta; the Rio Cordoba coal port is about 20 km to the south, at Cienaga."}
MT = "Published figure is probably million tonnes, not thousand."
VALUE_NOTE = {"BR2b": MT, "BR6b": MT, "BR10b": MT, "BR11b": MT, "BR13b": MT, "BR6d": "120,000 thousand t is impossible for ferromanganese; probably tonnes.", "MX8a": "Described as cement; Punta Venado is known for limestone aggregate.",
              "CL1a": "Angamos and Mejillones (Angamos terminal) are the same point in the source: do not add the two."}
MINERAL = {"aluminum": "aluminium", "alumina": "aluminium", "bauxite": "aluminium", "iron": "iron_ore", "chromite": "chromium", "potassium": "potash", "phosphate": "phosphate", "lead-zinc": "zinc", "silver-zinc": "zinc", "lead-silver": "lead",
           **{k: k for k in "copper gold silver zinc lead tin nickel cobalt niobium molybdenum manganese lithium fluorspar barite coal salt titanium vanadium magnesium selenium indium cadmium ferroalloys potash".split()}}
ISO_ALIAS = {"Russia": "RUS", "Republic of Korea": "KOR", "Mexico": "MEX"}
EXTRA = [("CO4a", "Cerrejon", None, 70, "inferred", "Port owned by Cerrejon Ltd.; the source says only domestic coal.", TAG)]
# country of port | words in FEED_SOURCE | our record (o = occurrence, p = project) | basis | products (regex, blank = all)
FEEDS = [l.split("|") for l in """AR|Alumbrera|o1945|named|
BR|Saraca|o1227226|named|
BR|Bela Cruz|o1226897|named|
BR|Itabirito|o1227081|named|
BR|Vargem Grande|o1227295|named|
BR|Paraopeba|o1227127|named|
BR|Pico Mine|o1227147|named|
BR|Onca Puma|o1227104|named|
BR|Jurati|o1227047|named|
BR|Alumar refinery|o1244774|named|
BR|São Luiz smelter|p88|named|
BR|Serra Norte|o1227293|named|
BR|Serra Sul|o1228490|named|
BR|Serra Leste|o1227290|named|
BR|São Luiz pellet|o1227210|named|
BR|Mina do Azul|o1227074|named|
BR|Sossego|o364409|named|
BR|Salobo|o1227186|named|
BR|Vila Nova|o1275816|named|
BR|near Araxa|o528739|named|niob
BR|Pitinga|o576512|named|
BR|Ouvidor|o467628|named|phosphate
BR|Casa de Pedra|o375445|named|
BR|Esperanca|o549324|named|
BR|Viga|o1227303|named|
BR|Fabrica|o375431|named|
BR|Itabira,|o1227025|named|
BR|Centrais|o1227077|named|
BR|Mariana|o1227062|named|
BR|Tubarao I,|o1227262|named|
BR|Tubarao II|o1227264|named|
BR|Hispanobras|o1227005|named|
BR|Samarco|o426409|group|iron
BR|Samarco|o375438|group|iron
BR|Ponta Ubu|o1244784|named|
CL|El Tesoro|o355702|named|
CL|Escondida|p107|named|
CL|Spence|o1227917|named|
CL|Gaby|o1227519|named|
CL|Chuquicamata|o467488|named|
CL|Radomiro Tomic|o508718|named|
CL|El Abra|o446563|named|
CL|Franke|o1227515|named|
CL|Mantos Blancos|o508245|named|
CL|Lomas Bayas|p39|named|
CL|Zaldivar|o356050|named|
CL|Caserones|o1227359|named|
CL|Esperanza|o1227507|named|
CL|La Negra|o1227385|named|lithium
CL|Salar de Atacama|p3851|named|lithium
CL|Salar de Atacama|o576187|named|potassium
CL|Cauchari/Olaroz|p120|named|
CL|Candelaria|o1227351|named|
CL|Mantoverde|p3714|named|
CL|Cerro Iman|o375513|named|
CL|Salvador|o425747|named|
CL|Northern Division|o467488|group|
CL|Northern Division|o508718|group|
CL|Carmen de Andacollo|o1227357|named|
CL|El Romeral|o401875|named|
CL|Los Colorados|o375504|named|
CL|Japonesa|o1227546|named|
CL|Collahuasi|p36|named|
CL|Cerro Colorado|o549777|named|
CL|Quebrada Blanca|o528978|named|
CL|Los Pelambres|o549754|named|
CL|San Cristobal|o1226821|named|
CL|Salar Grande|o1227717|named|
CL|El Teniente|o1227472|named|
CL|El Toqui|o1227487|named|
CL|Andina|o528953|named|
CL|Los Bronces|o446566|named|
CO|Cerro Matoso|o325220|named|nickel
CU|Local laterite|o507741|inferred|
CU|Local laterite|o1245458|inferred|
DO|Local laterite|o339214|inferred|
JM|Ewarton|o1228132|named|
JM|Kirkvine|o1228135|named|
JM|Jamalco|o1228134|named|
MX|Teziutlan|o1228271|named|
MX|La Encantada|o1228195|named|
MX|Hercules|o381895|named|
MX|La Caridad|o529078|named|
MX|mines in Sonora|o529078|group|copper
MX|mines in Sonora|o310058|group|copper
MX|Barita de Sonora|o1228224|named|
MX|Aquila|o1228154|named|
MX|Pena Colorada|o1228258|named|
MX|Guerrero Negro|o1228302|named|
MX|Merida|o1228226|named|
MX|Tamos|o1228269|named|
MX|Tepeaca|o1228312|named|
PE|Milpo|o1228351|group|
PE|Milpo|o1228343|group|
PE|Atacocha|o488214|named|
PE|Volcan|o1246780|group|
PE|Volcan|o467147|group|
PE|Cajamarquilla zinc refinery|o1228341|named|
PE|Cerro Verde|p3723|named|
PE|Antamina|p37|named|
PE|San Rafael|p3958|named|
PE|Marcona|o508321|named|
SR|Moengo|o1228388|named|
VE|Ferrominera Orinoco|o1228425|group|
VE|Ferrominera Orinoco|o375861|group|""".splitlines()]
# statements left without a link: export_id prefix (or exact), words, why
NOT_LINKED = [("BR3a", "Bayovar, Catalao, Tapira, Patos de Minas, Araxa, Cajati", "Not credible as published: Bayovar is in Peru and the Brazilian mines are 1,400-1,900 km from Aracaju."), ("BR7b", "Morro do Filipe Mine (Para State)", "No matching record."),
              ("BR8a", "Ore from Arapa state", "Region only."), ("BR9d", "Mines near Araxa and mines in Bahia", "Region only."), ("BR9f", "Ouvidor Mine", "A phosphate and niobium mine cannot supply copper wire."),
              ("BR11a", "Fazendao", "No iron ore record of that name."), ("BR13d", "Samarco Mineração S.A. mines", "Iron ore mines given as source of copper concentrate."),
              ("CL11c", "Escondida Mine", "Los Vilos is the port of Los Pelambres; Escondida is about 900 km away."), ("CL11d", "Escondida Mine", "Los Vilos is the port of Los Pelambres; Escondida is about 900 km away."),
              *[("CL14" + x, "Escondida Mine", "Escondida is about 1,050 km from San Antonio and has its own port, Caleta Coloso: doubtful.") for x in "bcdef"],
              ("CL16a", "Copiapo Mine", "No iron ore record of that name."), ("CO1c", "Cerro Matoso Mine", "A nickel mine cannot supply copper wire."), ("JM1a", "Alpart mines", "Alpart fed its own alumina refinery at Nain; bauxite from Discovery Bay came from other mines: doubtful."),
              ("MX1a", "CEMEX Nuevo Leon mines", "Company and region only."), ("MX4c", "CEMEX Sonora mines", "Company and region only."), ("MX6k", "Grupo México mines", "Company only."), *[("MX6" + x, "Cobre de Mexico refinery", "No matching record.") for x in "lmn"],
              ("MX10b", "San Luis Potosi mines", "Region only."), ("MX11a", "Altos Hornos de México mines", "Company only."), ("VE1a", "Maracaibo coalfields", "No matching record."), ("VE2a", "Maracaibo coalfields", "No matching record."),
              ("VE3b", "Domestic bauxite", "Country only."), ("GY1a", "Local ores", "Not named."), ("GY1b", "Local ores", "Not named."), ("GY1c", "Local ores", "Not named.")]


def slug(s): return re.sub(r"[^a-z0-9]+", "-", s.lower().translate(str.maketrans("áéíóúñãçâ", "aeiounaca"))).strip("-")


def tonnage(s):
    """'0.012 (contained in concentrate)' -> 0.012, 'contained in concentrate'"""
    m = re.fullmatch(r"([\d,]*\.?\d+)\s*(?:\((.*)\))?", s)
    return (float(m[1].replace(",", "")), m[2]) if m else (None, None)


def main():
    g, c = connect(); c.execute("SET lock_timeout='15s'")
    if "--undo" in sys.argv:
        c.execute("DROP TABLE IF EXISTS " + ", ".join(TABLES)); c.execute("DELETE FROM core.data_sources WHERE source_system=%s", (SRC,)); g.commit(); print("UNDONE"); return
    c.execute(DDL)
    with open(CSVF, encoding="cp1252", newline="") as f: R = [{k: " ".join((v or "").split()) for k, v in r.items()} for r in csv.DictReader(f)]
    c.execute("SELECT name, iso_code3 FROM core.jurisdictions WHERE level='COUNTRY' AND iso_code3 IS NOT NULL"); iso = {**dict(c.fetchall()), **ISO_ALIAS}
    ports, exp, src, used, words = {}, [], [], set(), set()
    nl = {(a, b): w for a, b, w in NOT_LINKED}; blocked = {a for a, b, _ in NOT_LINKED if "Escondida" in b}
    for r in R:
        n = r["PORTNAME"]; pid = f"{iso[r['COUNTRY']]}-{slug(n)}"[:60]
        la, lo = float(r["DDLAT"]), float(r["DDLONG"]); o = None if r["OWNER"] in ("NA", "") else r["OWNER"]
        ports.setdefault(pid, (pid, n, iso[r["COUNTRY"]], r["COUNTRY"], r["ADM1"], o, None if r["WPICODE"] in ("", "NA") else r["WPICODE"], r["NEWPORT"] != "Y", la, lo, lo, la, n in SUSPECT, SUSPECT.get(n), r["FACID"], SRC, TAG))
        e = r["PORTPRODID"]; e = e + "-esquivel" if n == "Port Esquivel" else e; t, basis = tonnage(r["EST_ANN_TONN"]); note = VALUE_NOTE.get(e)
        if note and ("probably" in note): t = None
        dest = r["DEST"]; ds = []
        for w in re.split(r",\s*(?:and\s+)?|\s+and\s+|;\s*", re.sub(r"Trinidad and Tobago", "TTO_", re.sub(r"\([^)]*\)", "", dest))):
            w = w.strip()
            if w == "TTO_": ds.append("TTO")
            elif w in iso: ds.append(iso[w])
            elif w and w not in ("NA",): words.add(w)
        com, ex = r["COMM_EXPD"], r["FORM_COMM"]; k = MINERAL.get(com.lower()); k = "niobium" if ex == "Ferroniobium" else "nickel" if ex == "Ferronickel" else k
        exp.append((e, pid, k, com, None if ex == "NA" else ex, r["EST_ANN_TONN"], t, basis, note, None if dest in ("NA", "") else dest, list(dict.fromkeys(ds)), None if r["FEED_SOURCE"] in ("NA", "") else r["FEED_SOURCE"], r["SOURCEID"], SRC, TAG))
        for i, (cc, w, target, b, prod) in enumerate(FEEDS):
            if r["GENC_CC"] == cc and w in r["FEED_SOURCE"] and (not prod or re.search(prod, f"{com} {ex}".lower())) and not (e in blocked and w == "Escondida"):
                used.add(i); src.append((e, w.strip(",").replace("Jurati", "Juruti"), int(target[1:]) if target[0] == "o" else None, int(target[1:]) if target[0] == "p" else None, b, None, TAG))
    ids = {x[0] for x in exp}; assert len(ports) == 74 and len(exp) == 230 == len(ids), (len(ports), len(exp), len(ids))
    assert not {a for a, *_ in NOT_LINKED} - ids and not set(VALUE_NOTE) - ids and not set(SUSPECT) - {p[1] for p in ports.values()}
    print("FEEDS rules unused:", [FEEDS[i] for i in range(len(FEEDS)) if i not in used]); print("destination words kept as text:", sorted(words))
    src += EXTRA + [(a, b, None, None, "not_linked", w, TAG) for a, b, w in NOT_LINKED]
    execute_values(c, "INSERT INTO core.export_ports VALUES %s", list(ports.values()), template="(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,ST_SetSRID(ST_MakePoint(%s,%s),4326),%s,%s,%s,%s,%s)")
    execute_values(c, "INSERT INTO markets.port_exports VALUES %s", exp)
    execute_values(c, "INSERT INTO markets.port_export_sources (export_id,feed_name,occurrence_id,project_id,link_basis,note,created_by) VALUES %s", src)
    c.execute("""UPDATE markets.port_export_sources s SET distance_km = round((ST_Distance(p.geom::geography, coalesce(o.geog, j.geom::geography))/1000)::numeric, 0) FROM markets.port_exports e JOIN core.export_ports p USING (port_id), markets.port_export_sources s2
                 LEFT JOIN core.occurrences o ON o.occurrence_id = s2.occurrence_id LEFT JOIN core.projects j ON j.project_id = s2.project_id WHERE s2.link_id = s.link_id AND e.export_id = s.export_id AND NOT p.position_suspect""")
    c.execute("""INSERT INTO core.data_sources (source_system, publisher, dataset_name, licence, licence_url, attribution_required, attribution_text, is_loaded, licence_status, caveats, evidence_location, evidence_date)
                 VALUES (%s, 'U.S. Geological Survey', 'Mineral exporting ports of Latin America and the Caribbean (2016)', 'U.S. public domain (USGS data release; metadata: no use constraints)', 'https://www.usgs.gov/information-policies-and-instructions/copyrights-and-credits', false, %s, true, 'OK', %s, %s, '2026-12-23')""",
              (SRC, CREDIT, "Estimates for about 2010-2016; tonnage unit not stated in the metadata; a few source errors flagged.", "https://www.sciencebase.gov/catalog/item/58093603e4b0f497e78f3f31 (metadata PORTS_LAC.xml)"))
    c.execute("GRANT SELECT ON " + ", ".join(TABLES) + " TO cm_app_readonly")
    c.execute("SELECT link_basis, count(*), count(DISTINCT coalesce('p'||project_id,'o'||occurrence_id)) FROM markets.port_export_sources GROUP BY 1"); print("links", c.fetchall())
    c.execute("""SELECT DISTINCT p.name, s.feed_name, coalesce(o.name, j.name), s.link_basis, s.distance_km FROM markets.port_export_sources s JOIN markets.port_exports e USING (export_id) JOIN core.export_ports p USING (port_id)
                 LEFT JOIN core.occurrences o ON o.occurrence_id=s.occurrence_id LEFT JOIN core.projects j ON j.project_id=s.project_id WHERE s.link_basis <> 'not_linked' ORDER BY 5 DESC NULLS FIRST LIMIT 45"""); [print("  ", *x, sep=" | ") for x in c.fetchall()]
    c.execute("SELECT e.export_id, e.feed_source FROM markets.port_exports e WHERE feed_source IS NOT NULL AND NOT EXISTS (SELECT 1 FROM markets.port_export_sources s WHERE s.export_id=e.export_id)"); print("feed text without any link row:", c.fetchall())
    c.execute("SELECT export_id, tonnage_text, tonnage_kt, value_note FROM markets.port_exports WHERE tonnage_kt IS NULL"); print("no number:", c.fetchall())
    if "--dry" in sys.argv: g.rollback(); print("DRY - rolled back")
    else: g.commit(); print("COMMITTED")


if __name__ == "__main__": main()
