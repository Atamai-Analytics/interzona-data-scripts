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
Side tables (added 2026-12-23), read together with the two above by app versions that know documents and "part of":
Nodes (markets.kg_nodes_ext): document:<document_id> (active library documents; a node only when it links to something).
Edges (markets.kg_edges_ext, edge_id from 1,000,001):
  covers              document -> project/site/company/country/mineral   the document's own subject fields, and the records that cite it
                                              (resource figures, extracted facts, ownership, notes, financial statements); weight = number of citing records
  part_of             site -> project         a component (smelter, plant, pit) of a catalogued project, from data/kg_site_matches.json
Ports (markets.kg_nodes_ports, markets.kg_edges_ports, edge_id from 2,000,001; from load_lac_ports_20261223.py, Latin America and the Caribbean, about 2010-2016,
and load_african_ports_20261226.py, Africa, about 2019; African products flagged likely_import are left out, and African figures are port capacity, not tonnage):
  port:<port_id> nodes, plus the feeding sites and destination countries that are not in kg_nodes
  ships_through       project/site -> port        mine, plant or project named as feed source
  ships_to            port -> country             named destinations only (not regions)
                      mineral on ships_through / ships_to = comma-separated keys: the app joins mine -> port -> country only where one is shared
  exports             port -> mineral             tonnages in detail, no weight: gross, contained and refined tonnages do not add up
  located_in          port/new site -> country;   owns  company -> port, where the owner is one of our companies (PORT_OWNERS)
Same place listed twice: data/kg_site_matches.json (same_as = the site becomes the project's node; review = undecided, left separate;
connector false = a general listing naming unrelated operators: kg_nodes.connector = false, never a stepping stone in a chain).
Owner names without a company id are matched to core.companies by exact name (legal suffixes ignored) when only one company fits.
Stratellar (licensed) is NOT used, and library documents about it are left out. A rebuild with under 90% of the previous nodes or edges is
refused unless --force. Usage: python build_knowledge_graph.py [--dry] [--force]
"""
import os, sys, re, json, collections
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
PORT_OWNERS = {"Companhia Vale do Rio Doce (VALE S.A.)": "Vale S.A.", "CODELCO Chile / Complejo Portuario Mejillones": "Corporación Nacional del Cobre de Chile (Codelco)",
               "Codelco Chile": "Corporación Nacional del Cobre de Chile (Codelco)", "Glencore plc": "Glencore plc"}
PORT_LABEL = {"No formal name - Transhipment offshore terminal": "Guyana offshore transhipment terminal"}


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


LEGAL = r"\b(ltd|limited|inc|incorporated|corp|corporation|plc|llc|sa|ag|nv|co|company|pty|group|holdings|the|se|asa|ab|oyj)\b"


def namekey(s):
    """Company name without bracketed remarks, punctuation and legal suffixes."""
    s = re.sub(r"[^\w]+", " ", re.sub(r"\(.*?\)", " ", s.lower()))
    return re.sub(r"\s+", " ", re.sub(LEGAL, " ", s)).strip()


def doc_label(title):
    """Short label for a document node: the title without our summary wording, cut at a word."""
    t = re.sub(r"^Interzona summary \(own words\):\s*", "", title)
    t = re.sub(r"\s*-\s*Interzona summary \(own words.*$", "", t).strip()
    return t if len(t) <= 110 else t[:108].rsplit(" ", 1)[0].rstrip(" ,;:-(") + "\u2026"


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
    companies = {}
    # load_company_details_20261229.py re-tagged modified_by: its backup says which head offices it added (none before) and which were GLEIF's
    prior = {r[0]: r for r in json.load(open(os.path.join(HERE, "data", "company_details_before_20261229.json"), encoding="utf-8"))}
    web_hq = {i for i, r in prior.items() if r[1] is None}
    gleif_hq = {r[0] for r in json.load(open(os.path.join(HERE, "data", "gleif_companies_before_20261229.json"), encoding="utf-8"))}
    # owners added by load_new_parents_20261229.py: the list says where each country came from
    new_src = {o["name"]: o["hq_source"] or "" for o in json.load(open(os.path.join(HERE, "data", "new_parents_20261229.json"), encoding="utf-8"))["owners"]}
    cur.execute("SELECT company_id, name FROM core.companies WHERE created_by = 'new_parents_20261229'")
    for i, nm in cur.fetchall(): (gleif_hq if new_src[nm].startswith("GLEIF") else web_hq).add(i)
    cur.execute("SELECT company_id FROM core.companies WHERE created_by = 'vedanta_group_20261229'")  # link_vedanta_group_20261229.py: all four checked against GLEIF
    gleif_hq |= {r[0] for r in cur.fetchall()}
    cur.execute("""SELECT c.company_id, c.name, c.ticker, c.exchange, c.company_type, c.stage, c.hq_jurisdiction_id, c.modified_by = 'gleif_companies_20261229' FROM core.companies c WHERE c.is_active""")
    for cid, name, tk, ex, ctype, stage, hq, gleif in cur.fetchall():
        det = ", ".join(x for x in [f"{ex}:{tk}" if tk and ex else tk, ctype, stage] if x)
        companies[cid] = node(f"company:{cid}", "company", name, det or None)
        if hq in jiso:
            edges.append((companies[cid], "headquartered_in", country(jiso[hq]), None, None, None,
                          "GLEIF LEI data, 29 December 2026 (CC0), matched by company name" if gleif or cid in gleif_hq else "Web research, 29 December 2026 (company websites, filings and directories)" if cid in web_hq else "Company records (annual reports, exchange filings)"))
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
    with open(os.path.join(HERE, "data", "kg_site_matches.json"), encoding="utf-8") as f:
        matches = json.load(f)["matches"]
    for pid, name, cid, jid, status, atype, cn, doc, occ in cur.fetchall():
        if occ:
            occ_project[occ] = f"project:{pid}"
        det = ", ".join(x for x in [(atype or "").lower() or None, (status or "").lower() or None] if x)
        projects[pid] = (node(f"project:{pid}", "project", name, det or None), cid, doc)
        if jid in jiso:
            edges.append((projects[pid][0], "located_in", country(jiso[jid]), None, None, None, doc or "Project records"))
        if cn and cn not in SKIP_COMMODITY:
            edges.append((projects[pid][0], "produces", mineral(mkey(cn)), None, mkey(cn), "primary commodity", doc or "Project records"))
    for m in matches:
        if m["relation"] == "same_as" and m["project_id"] in projects:
            occ_project.setdefault(m["occurrence_id"], projects[m["project_id"]][0])
    byname = collections.defaultdict(set)
    for cid in companies:
        byname[namekey(nodes[companies[cid]][1])].add(cid)
        old = re.search(r"\(formerly ([^,)]+)", nodes[companies[cid]][1])  # owner lists still print the old name: "Canadian Phosphate Limited (formerly Fertoz Limited)"
        if old:
            byname[namekey(old[1])].add(cid)
    renamed = 0
    cur.execute("""SELECT o.project_id, o.company_id, o.owner_name, o.share_pct::float, o.as_of_year, coalesce(d.title,
                          CASE WHEN o.created_by = 'claude_project_gaps_20261231' AND o.share_pct IS NULL AND o.as_of_year = 2026 AND EXISTS (SELECT 1 FROM core.au_major_projects a
                               WHERE a.project_id = o.project_id AND a.is_active) THEN 'Australian Government major projects list 2026 (company as listed)' END) FROM core.project_ownership o
                   LEFT JOIN docs.documents d ON d.document_id = o.source_document_id WHERE o.is_active""")
    owned = set()
    for pid, cid, oname, share, yr, doc in cur.fetchall():
        if pid not in projects:
            continue
        if cid not in companies and oname:
            fit = byname.get(namekey(oname), set()) if len(namekey(oname)) >= 3 else set()
            if len(fit) > 1:  # Talga AB beside Talga Group Ltd: the full name decides
                fit = {k for k in fit if nodes[companies[k]][1].lower() == oname.strip().lower()}
            if len(fit) == 1:
                cid = next(iter(fit)); renamed += 1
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
    cur.execute("""SELECT w.company_id, w.occurrence_id, o.name, o.commodities, core.iso3_of(o.country_name), w.share_pct::float, w.as_of_year, w.ownership_role, w.source_system, w.link_note
                   FROM core.occurrence_ownership w JOIN core.occurrences o USING (occurrence_id) WHERE w.is_active AND w.company_id IS NOT NULL""")
    has_mineral = {e[0] for e in edges if e[1] == "produces"}  # projects with a primary commodity
    for cid, oid, name, comms, iso, share, yr, role, srcsys, lnote in cur.fetchall():
        if cid not in companies:
            continue
        s = occ_project.get(oid) or node(f"site:{oid}", "site", name or f"Site {oid}", None)
        det = ", ".join(x for x in [f"{share:g}%" if share is not None else None, (role or "").lower().replace("_", " ") or None, str(yr) if yr else None, f"note: {lnote}" if lnote else None] if x)
        edges.append((companies[cid], "owns", s, share, None, det or None, "Company announcements of the sale" if srcsys == "COMPANY_SALES_2026" else f"USGS ({srcsys or 'Minerals Yearbook'})"))
        if iso:
            edges.append((s, "located_in", country(iso), None, None, None, "USGS"))
        cs = comms if isinstance(comms, list) else []
        # USGS lists minerals alphabetically, so the first is not the main one: a site shown as a project keeps the project's primary mineral
        if cs and cs[0] not in SKIP_COMMODITY and s not in has_mineral:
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

    # ---- company -> subsidiary with a record of its own (parent_company_id, 26 Dec 2026) ---------------------------------------------------
    cur.execute("SELECT parent_company_id, company_id FROM core.companies WHERE is_active AND parent_company_id IS NOT NULL ORDER BY 2")
    edges += [(companies[a], "owns", companies[b], None, None, "parent company", "Company records (company websites, filings and news releases, Dec 2026)") for a, b in cur.fetchall() if a in companies and b in companies]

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

    # ---- library documents and site components (side tables) ------------------------------------------------------------------------------
    ext_nodes, ext_edges = {}, []
    linked = {e[0] for e in edges} | {e[2] for e in edges}
    for m in matches:
        s, p = f"site:{m['occurrence_id']}", f"project:{m['project_id']}"
        if m["relation"] == "part_of" and s in linked and p in linked:
            ext_edges.append([s, "part_of", p, None, None, None, "Matched by Interzona on name, owner and location (USGS site list, project records)"])
    cur.execute("""SELECT d.document_id, d.title, d.document_type, d.publication_date, d.project_id, d.company_id, d.occurrence_id, d.jurisdiction_id, cm.commodity_name
                   FROM docs.documents d LEFT JOIN core.commodities cm USING (commodity_id)
                   WHERE d.is_active AND d.title NOT ILIKE '%%stratellar%%' AND coalesce(d.created_by, '') NOT ILIKE '%%stratellar%%'""")
    docs = {r[0]: r for r in cur.fetchall()}
    cites = collections.defaultdict(collections.Counter)  # (document, target) -> what cites it

    def occ_node(oid):
        return occ_project.get(oid) or f"site:{oid}"

    def cite(sql, what, target):
        cur.execute(sql)
        for did, ref, n in cur.fetchall():
            t = target(ref)
            if did in docs and t in linked:
                cites[(did, t)][what] += n

    proj, comp = (lambda i: f"project:{i}"), (lambda i: f"company:{i}")
    cite("SELECT source_document_id, occurrence_id, count(*) FROM core.resource_estimates WHERE is_active AND source_document_id IS NOT NULL AND occurrence_id IS NOT NULL GROUP BY 1, 2", "resource figure", occ_node)
    cite("SELECT document_id, project_id, count(*) FROM docs.extracted_facts WHERE project_id IS NOT NULL GROUP BY 1, 2", "extracted fact", proj)
    cite("SELECT document_id, company_id, count(*) FROM docs.extracted_facts WHERE company_id IS NOT NULL AND project_id IS NULL GROUP BY 1, 2", "extracted fact", comp)
    cite("SELECT document_id, occurrence_id, count(*) FROM docs.extracted_facts WHERE occurrence_id IS NOT NULL AND project_id IS NULL GROUP BY 1, 2", "extracted fact", occ_node)
    cite("SELECT source_document_id, project_id, count(*) FROM core.project_ownership WHERE is_active AND source_document_id IS NOT NULL GROUP BY 1, 2", "ownership record", proj)
    cite("SELECT source_document_id, project_id, count(*) FROM core.project_notes WHERE is_active AND source_document_id IS NOT NULL GROUP BY 1, 2", "project note", proj)
    cite("SELECT source_document_id, project_id, 1 FROM core.projects WHERE is_active AND source_document_id IS NOT NULL", "project record", proj)
    cite("SELECT source_document_id, company_id, count(*) FROM financials.statement_items WHERE is_active AND source_document_id IS NOT NULL GROUP BY 1, 2", "financial figure", comp)
    for did, title, dtype, pub, pid, cid, oid, jid, cn in docs.values():
        subject = {t for t in [pid and proj(pid), cid and comp(cid), oid and occ_node(oid), jid in jiso and f"country:{jiso[jid]}",
                               cn and cn not in SKIP_COMMODITY and f"mineral:{mkey(cn)}"] if t and t in linked}
        targets = subject | {t for (d, t) in cites if d == did}
        if not targets:
            continue
        own = "own-words summary by Interzona" if "own words" in title.lower() else None
        det = ", ".join(x for x in [dtype if not (own and dtype == "Summary") else None, own, str(pub) if pub else None, f"library document {did}"] if x)
        ext_nodes[f"document:{did}"] = ("document", doc_label(title), det)
        for t in sorted(targets):
            c = cites.get((did, t), {})
            words = ["subject of the document"] if t in subject else []
            words += [f"source of {n} {w}{'s' if n > 1 else ''}" for w, n in sorted(c.items(), key=lambda x: -x[1])]
            ext_edges.append([f"document:{did}", "covers", t, sum(c.values()) or None, None, "; ".join(words), "Interzona document library"])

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
    # ---- ports (side tables) ----------------------------------------------------------------------------------------------------------------
    port_nodes, port_edges = {}, []
    cur.execute("SELECT to_regclass('markets.port_export_sources')")
    if cur.fetchone()[0]:
        SRCS = {"USGS_LAC_PORTS_2016": ("USGS mineral exporting ports of Latin America and the Caribbean (Baker and others, 2016)", "about 2010-2016"),
                "USGS_AFRICA_PORTS_2021": ("USGS mineral exporting ports of Africa (Padilla and others, 2021)", "about 2019")}
        PS = {}  # port_id -> (source, period)
        base = set(nodes)  # country() and node() below may add to nodes; anything new belongs in the side table

        def side(i):
            if i not in base:
                port_nodes[i] = nodes[i]
            return i

        cur.execute("SELECT port_id, name, country_iso3, admin1, owner_operator, source_system FROM core.export_ports ORDER BY port_id")
        byname = {v[1]: k for k, v in nodes.items() if v[0] == "company"}
        for pid, name, iso, adm, owner, ssys in cur.fetchall():
            PS[pid] = PSRC, WHEN = SRCS[ssys]
            port_nodes[f"port:{pid}"] = ("port", PORT_LABEL.get(name, f"{name} (port)"), "; ".join(x for x in [adm, f"owner or operator: {owner}" if owner else None] if x))
            port_edges.append((f"port:{pid}", "located_in", side(country(iso)), None, None, None, PSRC))
            if owner in PORT_OWNERS:
                port_edges.append((byname[PORT_OWNERS[owner]], "owns", f"port:{pid}", None, None, f"port owner or operator, {WHEN}", PSRC))
        cur.execute("SELECT export_id, port_id, mineral, commodity, product_form, tonnage_kt::float, tonnage_basis, destination_iso3, capacity_value::float, capacity_unit, capacity_note, likely_import FROM markets.port_exports ORDER BY export_id")
        prod, dest, what, goods = collections.defaultdict(list), collections.defaultdict(list), {}, collections.defaultdict(set)
        for eid, pid, mk, com, form, kt, basis, isos, cap, unit, cnote, imp in cur.fetchall():
            txt = com if not form or form.lower() == com.lower() else f"{com.strip()} ({form[0].lower() + form[1:]})"
            what[eid] = (pid, mk or slug(com), txt)
            if imp:
                continue
            if mk and f"mineral:{mk}" in base:
                prod[pid, mk].append(txt + (f" {kt:,g} thousand t a year{', ' + basis if basis else ''}" if kt is not None else f", port capacity {cap:,g} {unit[0].lower() + unit[1:]}{' a year' if unit in ('Metric tons', 'Million metric tons') else ''}{' (one figure shared by several products)' if cnote else ''}" if cap is not None else ""))
            for iso in isos:
                dest[pid, iso].append(com.strip().lower()); goods[pid, iso].add(mk or slug(com))
        port_edges += [(f"port:{p}", "exports", f"mineral:{k}", None, k, f"{'; '.join(v)}; {PS[p][1]}", PS[p][0]) for (p, k), v in prod.items()]
        port_edges += [(f"port:{p}", "ships_to", side(country(i)), None, ",".join(sorted(goods[p, i])), f"{', '.join(dict.fromkeys(v))}; {PS[p][1]}", PS[p][0]) for (p, i), v in dest.items()]
        cur.execute("""SELECT s.export_id, s.occurrence_id, s.project_id, s.link_basis, o.name, core.iso3_of(o.country_name), o.commodities FROM markets.port_export_sources s LEFT JOIN core.occurrences o USING (occurrence_id)
                       WHERE s.link_basis <> 'not_linked' ORDER BY s.link_id""")
        feeds = collections.defaultdict(lambda: ([], set(), set()))
        for eid, oid, prj, basis, name, iso, comms in cur.fetchall():
            if prj:
                n = f"project:{prj}"
            else:
                n = occ_node(oid)
                if n not in base and n not in port_nodes:
                    port_nodes[n] = ("site", name, None)
                    port_edges.append((n, "located_in", side(country(iso)), None, None, None, "USGS"))
            f = feeds[n, what[eid][0]]
            f[0].append(what[eid][2]); f[1].add(basis); f[2].add(what[eid][1])
        note = {"group": "one of the operations of the company, operator or area USGS names", "inferred": "inferred by Interzona: USGS names no mine for this product"}
        for (n, pid), (txt, bases, mk) in feeds.items():
            PSRC, WHEN = PS[pid]
            port_edges.append((n, "ships_through", f"port:{pid}", None, ",".join(sorted(mk)), "; ".join([", ".join(dict.fromkeys(txt)), WHEN] + ([] if "named" in bases else [note[b] for b in sorted(bases)])), PSRC))
        for i in set(nodes) - base:
            del nodes[i]
        bad = [e for e in port_edges for x in (e[0], e[2]) if x not in nodes and x not in port_nodes]
        assert not bad, bad[:3]
        print("ports:", dict(collections.Counter(v[0] for v in port_nodes.values())), dict(collections.Counter(e[1] for e in port_edges)))
    by_rel = collections.Counter(e[1] for e in edges)
    by_type = collections.Counter(v[0] for v in nodes.values())
    print(len(nodes), "nodes", dict(by_type))
    print(len(edges), "edges", dict(by_rel))
    print(renamed, "owner names matched to a company record;", sum(m["relation"] == "same_as" for m in matches), "sites merged into projects")
    print("side tables:", len(ext_nodes), "documents;", dict(collections.Counter(f"{e[1]} {e[2].split(':')[0]}" for e in ext_edges)))
    bad = [e for e in ext_edges if e[0] not in ext_nodes and e[0] not in nodes or e[2] not in nodes]
    assert not bad, bad[:3]
    if dry:
        print("dry run: nothing written"); return
    for tab, n in (("kg_nodes", len(nodes)), ("kg_edges", len(edges)), ("kg_nodes_ext", len(ext_nodes)), ("kg_edges_ext", len(ext_edges)), ("kg_nodes_ports", len(port_nodes)), ("kg_edges_ports", len(port_edges))):
        cur.execute("SELECT to_regclass(%s)", (f"markets.{tab}",))
        if cur.fetchone()[0]:
            cur.execute(f"SELECT count(*) FROM markets.{tab}")
            was = cur.fetchone()[0]
            if n < 0.9 * was and "--force" not in sys.argv:
                sys.exit(f"REFUSED: {tab} would drop from {was} to {n}. Nothing written; check the inputs or use --force.")
    cur.execute("DROP TABLE IF EXISTS markets.kg_edges_ext; DROP TABLE IF EXISTS markets.kg_nodes_ext")
    cur.execute("DROP TABLE IF EXISTS markets.kg_edges; DROP TABLE IF EXISTS markets.kg_nodes")
    cur.execute("CREATE TABLE markets.kg_nodes (id text PRIMARY KEY, type text NOT NULL, label text NOT NULL, detail text, connector boolean NOT NULL DEFAULT true)")
    cur.execute("""CREATE TABLE markets.kg_edges (edge_id serial PRIMARY KEY, src text NOT NULL REFERENCES markets.kg_nodes(id), rel text NOT NULL, dst text NOT NULL REFERENCES markets.kg_nodes(id),
                   weight numeric, mineral text, detail text, source text)""")
    execute_values(cur, "INSERT INTO markets.kg_nodes (id, type, label, detail) VALUES %s", [(k, *v) for k, v in nodes.items()], page_size=1000)
    execute_values(cur, "INSERT INTO markets.kg_edges (src, rel, dst, weight, mineral, detail, source) VALUES %s", edges, page_size=1000)
    cur.execute("CREATE INDEX ON markets.kg_edges (src); CREATE INDEX ON markets.kg_edges (dst)")
    blocked = [f"site:{m['occurrence_id']}" for m in matches if m.get("connector") is False]
    cur.execute("UPDATE markets.kg_nodes SET connector = false WHERE id = ANY (%s)", (blocked,))
    print(cur.rowcount, "of", len(blocked), "general listings barred from connecting companies")
    cur.execute("CREATE TABLE markets.kg_nodes_ext (LIKE markets.kg_nodes INCLUDING ALL)")
    cur.execute("CREATE TABLE markets.kg_edges_ext (edge_id integer PRIMARY KEY, src text NOT NULL, rel text NOT NULL, dst text NOT NULL REFERENCES markets.kg_nodes(id), weight numeric, mineral text, detail text, source text)")
    execute_values(cur, "INSERT INTO markets.kg_nodes_ext (id, type, label, detail) VALUES %s", [(k, *v) for k, v in ext_nodes.items()], page_size=1000)
    execute_values(cur, "INSERT INTO markets.kg_edges_ext VALUES %s", [(1000001 + i, *e) for i, e in enumerate(ext_edges)], page_size=1000)
    cur.execute("CREATE INDEX ON markets.kg_edges_ext (src); CREATE INDEX ON markets.kg_edges_ext (dst)")
    cur.execute("DROP TABLE IF EXISTS markets.kg_nodes_ports, markets.kg_edges_ports")
    cur.execute("CREATE TABLE markets.kg_nodes_ports (LIKE markets.kg_nodes INCLUDING ALL)")
    cur.execute("CREATE TABLE markets.kg_edges_ports (LIKE markets.kg_edges_ext INCLUDING ALL)")
    execute_values(cur, "INSERT INTO markets.kg_nodes_ports (id, type, label, detail) VALUES %s", [(k, *v) for k, v in port_nodes.items()], page_size=1000) if port_nodes else None
    execute_values(cur, "INSERT INTO markets.kg_edges_ports VALUES %s", [(2000001 + i, *e) for i, e in enumerate(port_edges)], page_size=1000) if port_edges else None
    cur.execute("GRANT SELECT ON markets.kg_nodes, markets.kg_edges, markets.kg_nodes_ext, markets.kg_edges_ext, markets.kg_nodes_ports, markets.kg_edges_ports TO cm_app_readonly")
    g.commit()
    print("written")


if __name__ == "__main__":
    main()
