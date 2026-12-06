"""Knowledge graph of the critical-minerals platform: who owns what, where it is, what it produces, who restricts exports and who supplies whom.
Feeds /tools/graph and the knowledge_graph chat tool. Every edge carries its source; nothing is inferred beyond what the tables say.

Nodes (markets.kg_nodes): company:<company_id>, project:<project_id>, site:<occurrence_id> (USGS-listed sites linked to a company), country:<ISO3>
(and country:EU27), mineral:<key>, programme:eu_crma, investor:<slug>.
Edges (markets.kg_edges, src -> dst):
  owns                company -> project      core.project_ownership (company reports; share where given) / core.projects.company_id
  owns                company -> site         core.occurrence_ownership with company_id (USGS country chapters)
  located_in          project/site -> country
  produces            project/site -> mineral primary commodity
  headquartered_in    company -> country
  works_in            company -> mineral      core.company_commodities
  designated          project -> programme    EU CRMA strategic projects (core.project_designations)
  invested_in         investor -> company     lead investors of start-up rounds (core.company_funding_rounds)
  produces_share      country -> mineral      USGS world production shares (markets.supply_concentration), 5% or more, latest year
  restricts_exports   country -> mineral      OECD export-restriction inventory, controls in force in 2024 (same list as supply_risk)
  main_supplier_of    country -> country      top supplier with 40%+ of a major importer's imports of a mineral stage (CEPII BACI 2022-24,
                                              markets.country_exposure), US$100m+ a year
Stratellar (licensed) is NOT used. Usage: python build_knowledge_graph.py [--dry]
"""
import os, sys, re, collections
import psycopg2
from psycopg2.extras import execute_values

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")

CONTROL = ["Export prohibition", "Export quota", "Licensing requirement", "Qualified exporters list", "Domestic market obligation", "Captive mining"]
# commodity names (core.commodities, USGS concentration tables) -> mineral key; anything else -> lowercase English name below
SYMBOL = {"Al": "aluminium", "Alumina": "aluminium", "Bauxite": "aluminium", "Aluminum": "aluminium", "Sb": "antimony", "Bi": "bismuth", "Chrome": "chromium", "Cr": "chromium",
          "Chromium": "chromium", "Co": "cobalt", "Cu": "copper", "Fluorite": "fluorspar", "Ga": "gallium", "Ge": "germanium", "Graphite": "graphite", "Graphite (Natural)": "graphite",
          "Pb": "lead", "Li": "lithium", "Mg": "magnesium", "Magnesia": "magnesium", "Magnesium Metal": "magnesium", "Mn": "manganese", "Manganese Ore": "manganese", "Ni": "nickel",
          "Nb": "niobium", "Niobium (Columbium)": "niobium", "Pd": "palladium", "PGE": "pgm", "Platinum-Group Metals": "pgm", "Pt": "platinum", "Phosphate Rock": "phosphate", "P": "phosphate",
          "Potash": "potash", "K": "potash", "REE": "rare_earths", "Rare Earths": "rare_earths", "Ag": "silver", "Ta": "tantalum", "Te": "tellurium", "Sn": "tin", "Ti": "titanium",
          "Rutile": "titanium", "Ilmenite": "titanium", "Heavy Mineral Sand": "mineral_sands", "Titanium Mineral Concentrates": "titanium", "Titanium Sponge Metal": "titanium", "W": "tungsten",
          "V": "vanadium", "Zn": "zinc", "Zircon": "zirconium", "U": "uranium", "Au": "gold", "Fe": "iron_ore", "Mo": "molybdenum", "Coal": "coal", "Sc": "scandium", "Cs": "caesium",
          "Si": "silicon", "Silica Sand": "silica_sand", "Rh": "rhodium", "B": "boron", "Borate": "boron", "Br": "bromine", "Diamond": "diamond", "Salt": "salt", "In": "indium", "Re": "rhenium",
          "As": "arsenic", "Cd": "cadmium", "Hf": "hafnium", "Ir": "iridium", "S": "sulfur", "Se": "selenium", "Baryte": "barite", "Rare Earth Oxide": "rare_earths",
          "Rare earth oxide": "rare_earths"}
LABEL = {"pgm": "Platinum group metals", "rare_earths": "Rare earths", "iron_ore": "Iron ore", "mineral_sands": "Mineral sands", "silica_sand": "Silica sand", "phosphate": "Phosphate rock",
         "graphite": "Graphite", "aluminium": "Aluminium", "titanium": "Titanium"}
SKIP_COMMODITY = {"Tio2 Pigment"}


def mkey(name):
    if name is None:
        return None
    name = str(name).strip()
    if name in SYMBOL:
        return SYMBOL[name]
    k = name.lower().replace(" ", "_")
    return k


def mlabel(k):
    return LABEL.get(k, k.replace("_", " ").capitalize())


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", s.lower()).strip("_")[:60]


def main():
    dry = "--dry" in sys.argv
    g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV.get("LITHODAT_DB_PORT", "5432"), dbname="interzona_cm",
                         user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"], sslmode="require")
    cur = g.cursor()
    nodes = {}  # id -> (type, label, detail)
    edges = []  # (src, rel, dst, weight, mineral, detail, source)

    def node(i, t, label, detail=None):
        if i not in nodes or (detail and not nodes[i][2]):
            nodes[i] = (t, label, detail)
        return i

    cur.execute("SELECT iso_code3, name FROM core.jurisdictions WHERE level = 'COUNTRY' AND iso_code3 IS NOT NULL")
    cname = dict(cur.fetchall())
    cname.update({"EU27": "European Union (EU-27)", "TWN": "Taiwan", "USA": "United States", "GBR": "United Kingdom", "KOR": "South Korea", "RUS": "Russia", "COD": "DR Congo",
                  "VNM": "Vietnam", "LAO": "Laos", "IRN": "Iran", "TUR": "Türkiye", "CZE": "Czechia", "BOL": "Bolivia", "VEN": "Venezuela", "TZA": "Tanzania", "S19": "Taiwan"})

    def country(iso):
        iso = "TWN" if iso == "S19" else iso
        return node(f"country:{iso}", "country", cname.get(iso, iso))

    def mineral(k):
        return node(f"mineral:{k}", "mineral", mlabel(k))

    # country of a jurisdiction (itself or its parent)
    cur.execute("""SELECT j.jurisdiction_id, coalesce(CASE WHEN j.level = 'COUNTRY' THEN j.iso_code3 END, p.iso_code3, pp.iso_code3)
                   FROM core.jurisdictions j LEFT JOIN core.jurisdictions p ON p.jurisdiction_id = j.parent_jurisdiction_id
                   LEFT JOIN core.jurisdictions pp ON pp.jurisdiction_id = p.parent_jurisdiction_id""")
    jiso = {a: b for a, b in cur.fetchall() if b}

    # ---- companies ------------------------------------------------------------------------------------------------------------------------
    cur.execute("""SELECT c.company_id, c.name, c.ticker, c.exchange, c.company_type, c.stage, c.hq_jurisdiction_id FROM core.companies c WHERE c.is_active""")
    companies = {}
    for cid, name, tk, ex, ctype, stage, hq in cur.fetchall():
        det = ", ".join(x for x in [f"{ex}:{tk}" if tk and ex else tk, ctype, stage] if x)
        companies[cid] = node(f"company:{cid}", "company", name, det or None)
        if hq in jiso:
            edges.append((companies[cid], "headquartered_in", country(jiso[hq]), None, None, None, "Company records (annual reports, exchange filings)"))
    cur.execute("""SELECT x.company_id, cm.commodity_name, x.commodity_role FROM core.company_commodities x JOIN core.commodities cm USING (commodity_id) WHERE x.is_active""")
    for cid, cn, role in cur.fetchall():
        if cid in companies and cn not in SKIP_COMMODITY:
            edges.append((companies[cid], "works_in", mineral(mkey(cn)), None, mkey(cn), (role or "").lower() or None, "Company records (annual reports, exchange filings)"))

    # ---- projects and ownership ------------------------------------------------------------------------------------------------------------
    cur.execute("""SELECT p.project_id, p.name, p.company_id, p.jurisdiction_id, p.status, p.asset_type, cm.commodity_name, d.title, p.occurrence_id
                   FROM core.projects p LEFT JOIN core.commodities cm ON cm.commodity_id = p.primary_commodity_id
                   LEFT JOIN docs.documents d ON d.document_id = p.source_document_id WHERE p.is_active""")
    projects = {}
    occ_project = {}  # a USGS site that is a catalogued project becomes that project's node
    for pid, name, cid, jid, status, atype, cn, doc, occ in cur.fetchall():
        if occ:
            occ_project[occ] = f"project:{pid}"
        det = ", ".join(x for x in [(atype or "").lower() or None, (status or "").lower() or None] if x)
        projects[pid] = (node(f"project:{pid}", "project", name, det or None), cid, doc)
        if jid in jiso:
            edges.append((projects[pid][0], "located_in", country(jiso[jid]), None, None, None, doc or "Project records"))
        if cn and cn not in SKIP_COMMODITY:
            edges.append((projects[pid][0], "produces", mineral(mkey(cn)), None, mkey(cn), "primary commodity", doc or "Project records"))
    cur.execute("""SELECT o.project_id, o.company_id, o.owner_name, o.share_pct::float, o.as_of_year, d.title FROM core.project_ownership o
                   LEFT JOIN docs.documents d ON d.document_id = o.source_document_id WHERE o.is_active""")
    owned = set()
    for pid, cid, oname, share, yr, doc in cur.fetchall():
        if pid not in projects:
            continue
        src = companies.get(cid) or node(f"company:x_{slug(oname or 'unknown')}", "company", oname or "Unknown owner", "named owner, not in the company table")
        det = f"{share:g}%" if share is not None else "share not given"
        if yr:
            det += f" ({yr})"
        edges.append((src, "owns", projects[pid][0], share, None, det, doc or "Company reports"))
        owned.add((src, projects[pid][0]))
    for pid, (nid, cid, doc) in projects.items():
        if cid in companies and (companies[cid], nid) not in owned:
            edges.append((companies[cid], "owns", nid, None, None, "operator / owner (share not given)", doc or "Project records"))

    # EU CRMA strategic projects
    cur.execute("""SELECT project_id, scope, approval_date, value_chain_stage FROM core.project_designations WHERE is_active AND project_id IS NOT NULL""")
    for pid, scope, ad, stage in cur.fetchall():
        if pid in projects:
            p = node("programme:eu_crma", "programme", "EU CRMA strategic projects", "Critical Raw Materials Act, Article 6-7 selections")
            edges.append((projects[pid][0], "designated", p, None, None, ", ".join(x for x in [scope, stage, f"approved {ad}" if ad else None] if x), "European Commission strategic project decisions"))

    # ---- USGS-listed sites linked to companies ---------------------------------------------------------------------------------------------
    cur.execute("""SELECT w.company_id, w.occurrence_id, o.name, o.commodities, core.iso3_of(o.country_name), w.share_pct::float, w.as_of_year, w.ownership_role, w.source_system
                   FROM core.occurrence_ownership w JOIN core.occurrences o USING (occurrence_id) WHERE w.is_active AND w.company_id IS NOT NULL""")
    for cid, oid, name, comms, iso, share, yr, role, srcsys in cur.fetchall():
        if cid not in companies:
            continue
        s = occ_project.get(oid) or node(f"site:{oid}", "site", name or f"Site {oid}", None)
        det = ", ".join(x for x in [f"{share:g}%" if share is not None else None, (role or "").lower().replace("_", " ") or None, str(yr) if yr else None] if x)
        edges.append((companies[cid], "owns", s, share, None, det or None, f"USGS ({srcsys or 'Minerals Yearbook'})"))
        if iso:
            edges.append((s, "located_in", country(iso), None, None, None, "USGS"))
        cs = comms if isinstance(comms, list) else []
        if cs and cs[0] not in SKIP_COMMODITY:
            edges.append((s, "produces", mineral(mkey(cs[0])), None, mkey(cs[0]), ", ".join(cs[:4]), "USGS"))

    # ---- start-up funding -------------------------------------------------------------------------------------------------------------------
    cur.execute("""SELECT company_id, lead_investors, round_type, amount_usd::float, announced_date, source_url FROM core.company_funding_rounds WHERE is_active AND lead_investors IS NOT NULL""")
    for cid, li, rt, amt, ad, url in cur.fetchall():
        if cid not in companies:
            continue
        txt = re.sub(r"\([^)]*\)", "", li)
        txt = re.sub(r"\b(also|and others|joined the final close|first close|led by)\b", ";", txt, flags=re.I)
        for part in re.split(r";|,|\band\b", txt):
            nm = part.strip(" .")
            nm = re.sub(r"\s+plus new investors$|^accounts advised by\s+", "", nm, flags=re.I).strip()
            if len(nm) < 3 or nm.lower() in ("others", "other investors", "angels", "existing investors", "family offices", "business angel networks", "new investors"):
                continue
            inv = node(f"investor:{slug(nm)}", "investor", nm)
            det = ", ".join(x for x in [rt, f"US${amt / 1e6:,.0f}m round" if amt else None, str(ad) if ad else None] if x)
            edges.append((inv, "invested_in", companies[cid], amt, None, det or None, url or "Funding announcement"))

    # ---- country -> mineral: production shares (USGS) -----------------------------------------------------------------------------------
    cur.execute("""WITH g AS (SELECT DISTINCT ON (commodity, stage) group_id, commodity, stage, data_year FROM markets.supply_concentration
                              WHERE is_active AND stage NOT IN ('reserves', 'capacity') ORDER BY commodity, stage, data_year DESC, group_id)
                   SELECT g.commodity, g.stage, g.data_year, core.iso3_of(c.country), c.country, c.share_pct::float FROM g JOIN markets.supply_concentration_countries c USING (group_id)
                   WHERE c.row_kind = 'listed' AND c.share_pct >= 5""")
    seen = set()
    for comm, stage, yr, iso, cn, share in cur.fetchall():
        if comm in SKIP_COMMODITY or not iso:
            continue
        k = mkey(comm)
        key = (iso, k, stage)
        if key in seen:
            continue
        seen.add(key)
        edges.append((country(iso), "produces_share", mineral(k), round(share, 1), k, f"{share:.0f}% of world {stage.replace('_', ' ')} ({comm}, {yr})", "USGS Mineral Commodity Summaries"))

    # ---- country -> mineral: export restrictions in force in 2024 (OECD) ----------------------------------------------------------------
    cur.execute("""SELECT m.mineral, e.country_iso3, string_agg(DISTINCT e.measure_type, '; ' ORDER BY e.measure_type)
                   FROM markets.risk_minerals m JOIN markets.export_restrictions e ON e.commodity = ANY (m.restriction_commodities)
                   WHERE e.year = 2024 AND e.measure_type = ANY (%s) AND coalesce(e.direction_of_change, '') <> 'elimination' GROUP BY 1, 2""", (CONTROL,))
    for k, iso, types in cur.fetchall():
        edges.append((country(iso), "restricts_exports", mineral(k), None, k, types, "OECD Inventory of Export Restrictions on Industrial Raw Materials (2024)"))

    # ---- country -> country: main suppliers of major importers (BACI) ----------------------------------------------------------------------
    cur.execute("""SELECT e.importer, e.top_supplier, e.mineral, e.stage, e.top_supplier_share_pct::float, e.imports_usd_m::float FROM markets.country_exposure e
                   JOIN markets.country_exposure_summary s USING (importer) WHERE s.imports_usd_m >= 1000 AND e.top_supplier_share_pct >= 40 AND e.imports_usd_m >= 100""")
    for imp, sup, k, stage, share, usd in cur.fetchall():
        if sup == imp:
            continue
        edges.append((country(sup), "main_supplier_of", country(imp), round(share, 1), k, f"{share:.0f}% of {cname.get(imp, imp)}'s {mlabel(k).lower()} {stage} imports (US${usd:,.0f}m a year, 2022-24)", "CEPII BACI (version 202601), Etalab Open Licence 2.0"))

    # one edge per (src, rel, dst): details and sources joined, the largest weight kept
    merged = {}
    for e in edges:
        if e[0] == e[2]:
            continue
        k = (e[0], e[1], e[2], e[4])
        if k not in merged:
            merged[k] = [e[3], e[4], [e[5]] if e[5] else [], [e[6]] if e[6] else []]
        else:
            m = merged[k]
            if e[3] is not None and (m[0] is None or e[3] > m[0]):
                m[0] = e[3]
            if e[5] and e[5] not in m[2]:
                m[2].append(e[5])
            if e[6] and e[6] not in m[3]:
                m[3].append(e[6])
    edges = [(k[0], k[1], k[2], m[0], k[3], "; ".join(m[2]) or None, "; ".join(m[3]) or None) for k, m in merged.items()]
    used = {e[0] for e in edges} | {e[2] for e in edges}
    nodes = {k: v for k, v in nodes.items() if k in used}
    by_rel = collections.Counter(e[1] for e in edges)
    by_type = collections.Counter(v[0] for v in nodes.values())
    print(len(nodes), "nodes", dict(by_type))
    print(len(edges), "edges", dict(by_rel))
    if dry:
        print("dry run: nothing written"); return
    cur.execute("DROP TABLE IF EXISTS markets.kg_edges; DROP TABLE IF EXISTS markets.kg_nodes")
    cur.execute("CREATE TABLE markets.kg_nodes (id text PRIMARY KEY, type text NOT NULL, label text NOT NULL, detail text)")
    cur.execute("""CREATE TABLE markets.kg_edges (edge_id serial PRIMARY KEY, src text NOT NULL REFERENCES markets.kg_nodes(id), rel text NOT NULL, dst text NOT NULL REFERENCES markets.kg_nodes(id),
                   weight numeric, mineral text, detail text, source text)""")
    execute_values(cur, "INSERT INTO markets.kg_nodes VALUES %s", [(k, *v) for k, v in nodes.items()], page_size=1000)
    execute_values(cur, "INSERT INTO markets.kg_edges (src, rel, dst, weight, mineral, detail, source) VALUES %s", edges, page_size=1000)
    cur.execute("CREATE INDEX ON markets.kg_edges (src); CREATE INDEX ON markets.kg_edges (dst)")
    cur.execute("GRANT SELECT ON markets.kg_nodes, markets.kg_edges TO cm_app_readonly")
    g.commit()
    print("written")


if __name__ == "__main__":
    main()
