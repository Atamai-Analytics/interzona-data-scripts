"""Placeholder positions in core.occurrences (2026-12-18): records whose point is a country, state/province or city centre, not the site.

Found 18 Dec 2026 after the GSC 1:5M geology link: well-known mines sat at city or province centres and so got wrong map units, water-risk
basins and conflict counts. Survey of every coordinate shared by 3+ active occurrences (3,205 points, 15,181 records):
  * USGS MRDS (edition 2016) places many non-US records only to the country or state/province: the point is the country polygon centroid
    (France 46.56 N 2.55 E: Tharsis-type records for all of France; Spain, Italy, Turkey, South Africa, Brazil, Iran, Guyana ...) or a
    state/province centre (Saskatchewan 54.419 N 105.891 W: all 11 potash mines; Ontario 50.073 N 85.833 W and 50.0 N 85.0 W: Sudbury
    mines; Queensland, NSW, WA, Catamarca, Salta, Perak, Peruvian departments, Yukon, BC ...). A few USGS regional-facility records
    (South/Southwest Asia, Latin America) do the same (India state centres; India 23 N 80 E, Cambodia 13 N 105 E, Thailand 16 N 101 E).
  * USGS Minerals Yearbook 2024 (load_myb2024 / myb2024_place.py): 29 Quebec rows whose location reads only 'Province of Quebec' were
    matched to the GeoNames town 'Quebec' (Quebec City, 46.812 N 71.215 W): Raglan, LaRonde, Canadian Malartic, Niobec, Horne ...
    They already carry TOWN_CENTROID, but the town is the province name, so the point says nothing about the site.
Not placeholders (left alone): US MRDS district / township points (many claims at one PLSS centre, a few km), MINEDEX mining-centre points,
GA Victoria goldfield points (parties and companies of one field), drill holes / lenses / sectors of one deposit, and real towns used by the
2024 yearbook (Skopje, Kigali, Shenzhen ...). The points fixed here were reviewed by hand (list POINTS below, 113 points).

Per record (members = active occurrences at a POINTS coordinate, rounded to 4 decimals, from the sources in SOURCES):
  SNAP        a unique same-name record elsewhere in the same country (shared distinctive name word, commodities overlap, one location
              within 10 km, not itself at a placeholder point; state/province points: within 700 km) -> the point moves to that record's
              position, position_accuracy SNAPPED (or the other record's own flag if it has one), a POSITION note is appended to comments.
              The two records are NOT merged (references untouched); merging is a possible later step.
  REGIONAL    no such record -> position unchanged, position_accuracy REGIONAL (app: 'position is approximate (regional scale)'; supply
              disruption already leaves REGIONAL out of distance answers), POSITION note appended.
  UNRELIABLE  the record names another country than the one it is filed under (e.g. Guinea bauxite filed under France, Nigerian tin under
              Niger) -> UNRELIABLE (never drawn, left out of distances), POSITION note appended.
Per-point tables, for every changed record (rows saved in LINKS for --undo): core.occurrence_geology_map, core.occurrence_water_risk and
core.occurrence_footprints rows are deleted and, for SNAP records only, rebuilt at the new point (same rules as the loaders: smallest map
polygon, smallest water unit, footprints within 1 km of either layer); geochem.sample_occurrence_links rows are deleted (the link builder
only links position_accuracy NULL) and is_nearest is re-set for the samples concerned.
NOT done here (run afterwards; they are full rebuilds): python load_ucdp_ged_20261214.py --derive ; python build_conflict_exposure.py ;
python build_facility_clusters.py ; python build_facility_supersede.py  (also after --undo).

Usage: python fix_placeholder_positions_20261218.py --review   write the plan CSV (+ candidate points CSV), no database writes
       python fix_placeholder_positions_20261218.py --dry      apply inside a transaction, print counts, ROLLBACK
       python fix_placeholder_positions_20261218.py            apply and commit (refuses if the backup table already exists)
       python fix_placeholder_positions_20261218.py --undo     restore positions, flags, comments and link rows; drop the audit tables
"""
import collections, csv, itertools, math, os, re, sys, time, unicodedata
import psycopg2
from psycopg2.extras import execute_values

TAG = "fix_placeholder_positions_20261218"
BAK = "core.occurrences_position_bak_20261218"
LINKS = "core.placeholder_fix_links_20261218"
HERE = os.path.dirname(os.path.abspath(__file__))
PLAN_CSV = os.path.join(HERE, "placeholder_positions_plan_20261218.csv")
CAND_CSV = os.path.join(HERE, "placeholder_positions_candidates_20261218.csv")
REVIEW, DRY, UNDO = "--review" in sys.argv, "--dry" in sys.argv, "--undo" in sys.argv
SOURCES = ("migration_mrds_20261014", "migration_usgs_swasia_20261110", "migration_usgs_lac_20261110", "migration_usgs_africa_20261110",
           "migration_usgs_china_20261110", "migration_usgs_indopac_20261110", "migration_usgs_myb2024_20261111")
LABEL = {"COUNTRY": "the centre of the country", "PROVINCE": "the centre of a state or province",
         "QUEBEC_CITY": "Quebec City (the 2024 yearbook gives only 'Province of Quebec', which was matched to the town of Quebec)"}
SRC_LABEL = {"migration_mrds_20261014": "USGS MRDS", "migration_canada_occ_20261103": "the Canadian provincial occurrence databases",
             "ontario_omi_20261207": "Ontario OMI", "migration_min4eu_20261111": "MIN4EU", "migration_ga_aus_occ_20261108": "Geoscience Australia",
             "migration_minedex_occ_20261108": "MINEDEX", "AtamaiAdmin": "SEGEMAR (Argentina)", "migration_usgs_africa_20261110": "USGS Africa facilities",
             "migration_usgs_swasia_20261110": "USGS South/Southwest Asia facilities", "migration_usgs_lac_20261110": "USGS Latin America facilities",
             "migration_usgs_indopac_20261110": "USGS Indo-Pacific facilities", "migration_yukon_minfile_20261116": "Yukon MINFILE"}

# (lat, lon rounded to 4 decimals, kind) - reviewed by hand 2026-12-18 from the --review candidates
POINTS = [
    (41.1411, 20.0702, "COUNTRY"),  # Albania, n=5: Guri I Pishkash Mine, Albania; Cervenake Area, Albania; Pish
    (28.1629, 2.6340, "COUNTRY"),  # Algeria, n=4: Guettara; Timezrit Mine; Zouggara; Zaccar Mine
    (-25.7314, 134.4885, "COUNTRY"),  # Australia, n=3: Kimberley; Murremurang Beach Sands; Brunswick River Beach Sa
    (47.5916, 14.1423, "COUNTRY"),  # Austria, n=4: Unterlaussa; Bauxite - Austria; Erzberg Mine; Bleiberg Mine
    (-22.1788, 23.8165, "COUNTRY"),  # Botswana, n=3: Tseila Hill; Kopong; Shashe Mine
    (-10.7710, -53.0890, "COUNTRY"),  # Brazil, n=13: Moro De Fraga; Trombetas; Catas Altas; Maracume River; Ribei
    (13.0000, 105.0000, "COUNTRY"),  # Cambodia, n=4: Unspecified; Angkor Wat; Ou Anlong; Snoul
    (36.5614, 103.8339, "COUNTRY"),  # China, n=6: MRDS Iridium site 10039047; Cu - Ni Sulfide Deposit W; Cu - 
    (-2.8744, 23.6564, "COUNTRY"),  # Congo, Democratic Republic of the, n=5: Cie. Grand Lacs Africains Mine; Kilo-Moto Mine; Sominki Mine
    (-1.4258, -78.7669, "COUNTRY"),  # Ecuador, n=10: Uimbi River; Cachabi River; Paute; Shulata; Yaro
    (26.4937, 29.8734, "COUNTRY"),  # Egypt, n=4: Sebaiya Mine; El Hamrawein Mine; The Kharga and Dakhla Phosp
    (64.4989, 26.2694, "COUNTRY"),  # Finland, n=9: Kemi Mine; Saattopora Mine; Keretti Mine; Hannukainen Mine; 
    (46.5297, 2.7171, "COUNTRY"),  # France, n=8: Boke-Gaoual; Boke; Fatala; Fria; Kamarang-Kukui
    (46.5635, 2.5540, "COUNTRY"),  # France, n=34: La Brasque; Bauxite - France; Joudreville Mine; Blanquette/C
    (51.1053, 10.3959, "COUNTRY"),  # Germany, n=8: Klettenberg; Siebengebirge; Siegerland; Wohverwahrt-Nammen M
    (7.9608, -1.2058, "COUNTRY"),  # Ghana, n=17: Yakau-Himakrom; Kapili Hill; Aketechi; Kalimbi Hill - Three 
    (39.0674, 22.9615, "COUNTRY"),  # Greece, n=6: Bauxite - Greece; Bauxite Distomon Mine; Bauxine Elefsinos M
    (10.4391, -10.9404, "COUNTRY"),  # Guinea, n=7: Aredor Mine; Kindia; Kindia-Friguiagbe; Tougue; Boke-Sangare
    (4.7934, -58.9741, "COUNTRY"),  # Guyana, n=11: East Montgomery; Kwakwani; Canje-Yurowa; Kopinang River Basi
    (14.8201, -86.6191, "COUNTRY"),  # Honduras, n=3: D.M. Palmilla; Yeseras Trinidad Copan; Tepanguare
    (47.1651, 19.4155, "COUNTRY"),  # Hungary, n=4: Rakhegy Ii; Halimba-Kislod; Bauxite - Hungary; Deaki-Lza
    (22.8829, 79.6166, "COUNTRY"),  # India, n=10: Adilabad; Summary of Deposits In Mysore; Balaghat Mine; Baba
    (23.0000, 80.0000, "COUNTRY"),  # India, n=5: Karaiyur; Kuttam; Odisha; Raiper; Raipur
    (32.7382, 54.1988, "COUNTRY"),  # Iran, n=12: Assad; Ab-Band; Boz Nein; Robat - Karim; Shah - Rokh
    (31.3576, 34.9673, "COUNTRY"),  # Israel, n=6: Timna Mine; Makhtesh Mine; Nahal Zin Mine; Oron Mine; Dead S
    (42.7946, 12.0737, "COUNTRY"),  # Italy, n=17: Sardinia; Bauxite - Italy; Balangero Mine; Raibl Mine; Salaf
    (-19.3702, 46.7071, "COUNTRY"),  # Madagascar, n=4: Sahanimora; Bikera River; Bauxite - Malagasy; Bemainty, Mada
    (-22.1302, 17.2198, "COUNTRY"),  # Namibia, n=3: Matchless Mine; Rahman Mine; Brandberg West
    (-41.8354, 171.7780, "COUNTRY"),  # New Zealand, n=7: Kanieri Mine; Taharoa Mine; Waverley Mine; Babelthaup; Saddl
    (17.4264, 9.3992, "COUNTRY"),  # Niger, n=7: Cominak Mine; Somair Mine; Amal. Tin Mines of Nigeria Mine; 
    (-6.4766, 145.2401, "COUNTRY"),  # Papua New Guinea, n=5: Yodda River; Mt. Victor Mine; Wau Mine; Ok Tedi Mine; Bougai
    (39.6003, -8.5609, "COUNTRY"),  # Portugal, n=8: Portugal; Dos Mouros Mine; Aljustrel Mine; Neves Corvo Mine;
    (45.8422, 24.9712, "COUNTRY"),  # Romania, n=3: Boicza; Bauxite - Romania; Ollalipian
    (61.9438, 96.5775, "COUNTRY"),  # Russian Federation, n=11: Blagodatnyy Mines Ural Region; Ural Mountains; Zapolyarni Mi
    (8.5613, -11.7905, "COUNTRY"),  # Sierra Leone, n=6: Sierra Leone Ore and Metals Gandama Mine; Diminco Mine; Sier
    (-29.0476, 25.2210, "COUNTRY"),  # South Africa, n=12: Saaiplaas Mine; Carolusberg Mine; Hoits Mine; Spektakel Mine
    (-28.9951, 25.0941, "COUNTRY"),  # South Africa, n=61: Dilokong Mine; Hendriksplaats Montrose Mine; Mooinooi Mine; 
    (40.2260, -3.6477, "COUNTRY"),  # Spain, n=25: Bauxite Spain; Filon Sur Mine; Tharsis Mine; Sotiel Mine; La
    (4.1278, -55.9111, "COUNTRY"),  # Suriname, n=10: Nassau Mountain; Paranam; Corantijn River; Onverdacht; Nasau
    (34.1101, 9.5631, "COUNTRY"),  # Tunisia, n=5: M'Dilla Mine; Redeyef Mine; Sehib Mine; Tamera-Douaria-Djerr
    (39.0592, 35.1812, "COUNTRY"),  # Turkey, n=14: Kure Mine; Seydisehir; Taurus Mountains; Milas; Elalmis
    (53.8862, -2.5911, "COUNTRY"),  # United Kingdom, n=4: Boulby Mine; Geevor Mine; Wheal Jane Mine; South Crofty Mine
    (7.1237, -66.1690, "COUNTRY"),  # Venezuela, n=8: Los Pijiguacos; Los Pijiguaos; Los Pijiguanos; Los Pijiguaos
    (-18.9971, 29.8732, "COUNTRY"),  # Zimbabwe, n=10: Renco Mine; Miriam Mine; Dorowa Mine; Blanket Mine; Freda/Re
    (-35.9974, -62.9993, "PROVINCE"),  # Argentina, n=6: Grossi-Nihuil; Allos Harnos; Andina; Riconda Jujuy; Carbomet
    (-34.5958, -68.6078, "PROVINCE"),  # Argentina, n=3: Paramillo De Uspallata; El Borbollon; El Salado
    (-30.8127, -68.8716, "PROVINCE"),  # Argentina, n=3: El Retamal; Maria Teresa; La Alumbrera
    (-27.2831, -66.9953, "PROVINCE"),  # Argentina, n=26: Alumbrera Mine; Unnamed Occurence; Agua Tapada Prospect; Mac
    (-26.3308, -65.6661, "PROVINCE"),  # Argentina, n=3: Alto De La Torre; Ruta Kennedy; Ruta Provincal
    (-24.2872, -64.8229, "PROVINCE"),  # Argentina, n=26: Esperanza Mine; Vicuna Mine; Rio Organullo Mine; Santa Ana M
    (-23.3087, -65.7670, "PROVINCE"),  # Argentina, n=12: Unnamed Occurence; Leon Mine; Rio Aguas Calientes Occurence;
    (-32.1665, 147.0116, "PROVINCE"),  # Australia, n=25: Gibsonvale Mine; Hawks Nest/Bridge Hill Mine; Tomago Mine; V
    (-25.4624, 122.1774, "PROVINCE"),  # Australia, n=18: Nullagine Mine; Argyle Mine; Friendly Creek Mine; North Kimb
    (-22.5704, 144.5470, "PROVINCE"),  # Australia, n=30: Elaine Mary; Duke; Granite Creek Mine; North Stradbroke Amc 
    (-18.7476, -58.1659, "PROVINCE"),  # Bolivia, n=5: Mutun, Central Sector; Mutun, South Sector; Mutun, North Sec
    (-18.4495, -44.6725, "PROVINCE"),  # Brazil, n=13: Tejucana Mine; Andradas; Pocos De Caldas; Santa Barbara; Cap
    (-14.5477, -48.3824, "PROVINCE"),  # Brazil, n=5: Codemin Mine; Tocantins Nickel; Tocantinscnt; Tocantins Leac
    (-10.9180, -62.8433, "PROVINCE"),  # Brazil, n=5: Best Mine; Brascan Mine; Brunadinho Mine; Paranapanema Mine;
    (-4.0339, -53.1227, "PROVINCE"),  # Brazil, n=8: Paragominas; Trombetas-Amazon Rivers; Ourem; Faro; Oriximina
    (-0.9984, -57.9993, "PROVINCE"),  # Brazil, n=3: Serra Leste; Serra De San Felix; Carajas -Serra Sul
    (48.5500, -83.0666, "PROVINCE"),  # Canada, n=3: Timmins Zn; (Facility) Schumacher Refinery; (Facility) Timmi
    (50.0000, -84.9999, "PROVINCE"),  # Canada, n=6: Combined Falconbridge Ni Operations; Inco  Combined Sudbury 
    (50.0731, -85.8325, "PROVINCE"),  # Canada, n=9: Beatrice Mine; Gersdorffite Mine; Tam O'Shanter Mine; Montca
    (54.4190, -105.8908, "PROVINCE"),  # Canada, n=11: Allan Mine; Bell Plaine Mine; Cloverhill Mine; Cory Mine; K-
    (54.7538, -124.7585, "PROVINCE"),  # Canada, n=5: Franklin Creek; Mc Donald Creek; Mineral Dyke Property; West
    (63.6319, -135.5080, "PROVINCE"),  # Canada, n=11: Barker Creek Mine; Black Hills Creek Mine; Clear Creek Mine;
    (-35.0098, -70.4281, "PROVINCE"),  # Chile, n=4: Plant at Teno; Plant near Curico; Quarry at Teno; Quarry nea
    (7.3429, -72.9163, "PROVINCE"),  # Colombia, n=10: El Diamante; La Mascota; San Celestino; San Cristobal; San A
    (48.5822, 6.1689, "PROVINCE"),  # France, n=5: Droitaumont; St. Pierremont; Rochonville/Adelaide; Anderny-C
    (48.9989, 6.5022, "PROVINCE"),  # France, n=5: Paradis; Montrouge; Terres-Rouge; Micheville-Brehain; Angevi
    (50.5970, 9.0338, "PROVINCE"),  # Germany, n=3: Hattorf Mine; Neuhof-Ellers Mine; Wintershall Mine
    (52.7602, 9.1554, "PROVINCE"),  # Germany, n=7: Bergmannessegen-Hugo Mine; Friedrichsall Mine; Niedersachsen
    (11.3500, 78.1800, "PROVINCE"),  # India, n=4: Processing Plant in Tamil Nadu Province; Quarry in Tamil Nad
    (14.6400, 78.5800, "PROVINCE"),  # India, n=9: Maithan Alloys Ltd.; One Mine in Nellore Ditrict; Plant in C
    (16.3200, 80.4400, "PROVINCE"),  # India, n=4: Bhavya Cement, Guntur; Durga Cement Works, Guntur; Narasimha
    (19.9300, 76.0200, "PROVINCE"),  # India, n=6: Facility in Nagpur District; Plant in Redi; Plant in Satara;
    (20.6700, 84.2400, "PROVINCE"),  # India, n=8: Plant in Sundargarh; Multiple plants in Karakola and Kamando
    (21.5500, 81.9600, "PROVINCE"),  # India, n=6: Facility in Kharsia; Facility in Siltra; IGC Siltara; Mine i
    (23.1300, 87.5800, "PROVINCE"),  # India, n=5: Ferroalloys Plant in Namobandh; Plant in Durgapur; Plant in 
    (23.4500, 78.3900, "PROVINCE"),  # India, n=3: Khatamba Mine; Hirapur Mine (Tigoda); Jhabua Mine
    (24.7594, 85.5924, "PROVINCE"),  # India, n=9: Surda Mine; Bagru Hills Mine; Mosaboni Mine; Rakha Mine; Jad
    (26.5848, 73.8492, "PROVINCE"),  # India, n=5: Kolihan Mine; Maton Mine; Balaria Mine; Chandmari Mine; Moch
    (-6.1645, 106.8330, "PROVINCE"),  # Indonesia, n=5: Cikotok; Mt. Muro; Prima Lirang Wetar Island; Lerokis; Kelia
    (-1.9982, 113.9995, "PROVINCE"),  # Indonesia, n=22: Kliripan; Bargoah; Burahol Mine; Karangnunggal; Kompeang
    (37.5882, 14.1446, "PROVINCE"),  # Italy, n=3: Pasquasia Mine; Realmonte Mine; Racalmuto Mine
    (36.9538, 138.8525, "PROVINCE"),  # Japan, n=7: Kamaishi Mine; Yanahara Mine; Shakarai Mine; Hirukodate Mine
    (36.9985, 127.9990, "PROVINCE"),  # Korea, Republic of, n=5: A-K3 Samilmyon B Plant  Ti; Chang-Hang; A-K4 Ulsan B Plant  
    (4.7700, 101.1092, "PROVINCE"),  # Malaysia, n=17: Tronoh Mine; Kinta Kellas Mine; Kramat Mine; Tanjong Mine; T
    (18.2507, -99.6670, "PROVINCE"),  # Mexico, n=4: Noche Buena Prospect; La Union Mine Group; San Agustin Mine 
    (31.8334, -116.5008, "PROVINCE"),  # Mexico, n=9: El Taraicito; Guadalupe Y Solis; El Salto; Trinidad; La Grul
    (31.8250, -6.1022, "PROVINCE"),  # Morocco, n=8: Sidi Lahcen Mine; Qued Zem Mine; Imiter Mine; Zagounder Mine
    (-17.7449, -69.9323, "PROVINCE"),  # Peru, n=4: Chontacollo Mina; Chontacollo Mina Veta I; Chontacollo Mina 
    (-16.5810, -71.4163, "PROVINCE"),  # Peru, n=4: Santa Cecilia, Mina; Tinajones, Prospecto; Hornillos 3, Pros
    (-16.3685, -70.7979, "PROVINCE"),  # Peru, n=8: Navidad, Mina; Mi Viejito, Mina; Navidad 1955, Mina; Santa R
    (-15.4761, -71.3971, "PROVINCE"),  # Peru, n=3: Lucerito, Prospecto; San Fernando No. 1, Prospecto; San Fern
    (-14.7478, -75.7297, "PROVINCE"),  # Peru, n=3: Nita No. 1, Cantera; Nita No. 2, Cantera; Nita No. 3, Canter
    (-14.2644, -70.0162, "PROVINCE"),  # Peru, n=14: San Luis 1, Mina; Chicasco No. 4, Mina; Volveremos, Mina; Vi
    (-13.3312, -74.5914, "PROVINCE"),  # Peru, n=4: Libertad Mina; Rosario Mina; Despreciada Mina; Carmen Deposi
    (-12.2312, -76.9431, "PROVINCE"),  # Peru, n=10: La Melchorita A, Cantera; La Melchorita B, Cantera; Lomo De 
    (-12.1479, -76.2497, "PROVINCE"),  # Peru, n=3: Farallon Surco; Huarochiri; Tamboraque
    (-12.0854, -76.8789, "PROVINCE"),  # Peru, n=5: La Divisoria, Cantera; Adelante, Cantera; Trinchera Zaypa, C
    (-11.8104, -76.2983, "PROVINCE"),  # Peru, n=6: Elvira Iv, Mina; Elvira Viii, Mina; Elvira Ix, Mina; Victori
    (-11.7329, -76.0042, "PROVINCE"),  # Peru, n=4: El Julio, Prospecto; La Sirena, Mina; Pachancoto Sur, Mina; 
    (-11.6615, -76.0817, "PROVINCE"),  # Peru, n=14: Segunda, Prospecto; Solitaria Y Sarita; San Juan, Prospecto;
    (-11.5951, -76.1339, "PROVINCE"),  # Peru, n=8: Austria Duvaz, Mina; Porvenir, Prospecto.; Mushcapata, Mina;
    (-11.4007, -76.3314, "PROVINCE"),  # Peru, n=5: Afortunada Solitaria, Mina; Adela, Mina; Sanguinetti, Prospe
    (-10.8279, -75.9847, "PROVINCE"),  # Peru, n=4: Yola, Mina; Delia, Mina; Chabela, Mina; San Jorge, Mina
    (-10.4771, -76.3081, "PROVINCE"),  # Peru, n=3: San Daniel, Mina; Catorce De Mayo No. 3, Mina; Catorce De Ma
    (-9.8521, -77.0556, "PROVINCE"),  # Peru, n=5: Santa Anita No. 17, Mina; San Andres, Mina; Tanash, Unidad M
    (-9.8313, -77.0581, "PROVINCE"),  # Peru, n=3: Casualidad, Mina; Quebrada Casacancha, Prospectos; Pucarodeo
    (11.0744, 122.9862, "PROVINCE"),  # Philippines, n=9: Hijo Mine; Placer Mine; Siana Mine; Bully Bueno Mine; Amacan
    (16.0000, 101.0000, "PROVINCE"),  # Thailand, n=5: Unspecified; Bo Hin Khao; Doi Ngom; LD; Mae Lama
    (46.8123, -71.2145, "QUEBEC_CITY"),  # Canada, n=29: DSO mine in Schefferville; Plant in Grenville-sur-la-Rouge; 
]

# Reviewed by hand: 2024 yearbook Quebec rows whose distinctive name word is shared by many zone records (so the automatic rule says 'ambiguous')
MANUAL = {1244879: 595675,   # Raglan Mine -> Mine Raglan (Katinniq), Nunavik
          1244882: 600087,   # Horne smelter -> Mine Horne (Remnor), Rouyn-Noranda (the smelter stands on the old Horne mine site)
          1244896: 599062,   # Fire Lake open pit mine -> Mine Fire Lake
          1244898: 594825,   # Mine in Bloom Lake -> Mine Lac Bloom
          1244922: 325315,   # North American Lithium Mine -> Quebec Lithium (USGS MRDS), the former Quebec Lithium mine at La Corne
          1244935: 603816}   # Mine in Iles-de-la-Magdalen -> Mine Seleine (salt), Iles-de-la-Madeleine

GEN = set("""mine mines deposit deposits prospect prospects quarry quarries plant plants mill mills smelter smelters refinery refineries complex operation operations
 project projects open pit underground the of de la le el del des du and in at near facility co company inc ltd limited corp corporation pty claim claims group
 occurrence occurence occurrences unnamed name unknown site sites works mina minas mining property area showing showings zone zones lode lodes reef reefs vein veins
 shaft no nos nr lease leases sa ab cantera canteras prospecto prospectos deposito yacimiento unidad minera veta sector grupo processing province district
 facility facilities production total summary unspecified multiple""".split())
WEAK = set("""river creek hill hills mount mountain mountains lake north south east west central upper lower new old great little big san santa santo sao
 rio cerro serra morro gold copper silver iron lead zinc tin nickel coal salt sand gravel limestone clay cement steel bauxite""".split())


def env():
    e = {}
    for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
        l = l.strip()
        if l and not l.startswith("#") and "=" in l:
            k, v = l.split("=", 1); e[k.strip()] = v.strip().strip('"').strip("'")
    return e


def connect():
    E = env()
    g = psycopg2.connect(host=E["LITHODAT_DB_HOST"], port=E["LITHODAT_DB_PORT"], dbname="interzona_cm", user=E["LITHODAT_DB_USER"],
                         password=E["LITHODAT_DB_PASSWORD"], keepalives=1, keepalives_idle=30)
    c = g.cursor(); c.execute("SET statement_timeout = 0")
    return g, c


def km(a1, o1, a2, o2):
    a1, o1, a2, o2 = map(math.radians, (a1, o1, a2, o2))
    return 6371 * 2 * math.asin(math.sqrt(math.sin((a2 - a1) / 2) ** 2 + math.cos(a1) * math.cos(a2) * math.sin((o2 - o1) / 2) ** 2))


def nums(n):
    return frozenset(re.findall(r"\d+", n or ""))


def norm(n):
    return " ".join(w for w in re.sub(r"[^a-z0-9 ]", " ", strip_acc((n or "").lower())).split() if w not in GEN or w.isdigit())


def strip_acc(s):
    return "".join(ch for ch in unicodedata.normalize("NFKD", s) if not unicodedata.combining(ch))


def toks(n):
    n = strip_acc((n or "").lower()); n = re.sub(r"\(facility\)", " ", n); n = re.sub(r"\bmrds \w+ site \d+\b", " ", n)
    return frozenset(x for x in re.sub(r"[^a-z0-9 ]", " ", n).split() if x not in GEN and not x.isdigit() and len(x) >= 3)


Occ = collections.namedtuple("Occ", "oid name country lat lon comm src pa key adm1")


def load(c):
    c.execute("""SELECT occurrence_id, name, country_name, lat, lon, coalesce(commodities, '{}'), created_by, position_accuracy, jurisdiction_path[2]
                 FROM core.occurrences WHERE is_active AND geom IS NOT NULL""")
    return [Occ(r[0], r[1], r[2], r[3], r[4], frozenset(r[5]), r[6], r[7], (round(r[3], 4), round(r[4], 4)), r[8]) for r in c.fetchall()]


def plan(c):
    occ = load(c)
    buckets = collections.defaultdict(list)
    for la, lo, kind in POINTS:
        for dla in (-1, 0, 1):
            for dlo in (-1, 0, 1): buckets[(math.floor(la * 100) + dla, math.floor(lo * 100) + dlo)].append((la, lo, kind))

    def point_of(o):  # the POINTS entry within 0.0003 deg (~30 m) of the record, if any (rounding can split one point over two 4-decimal keys)
        for la, lo, kind in buckets.get((math.floor(o.lat * 100), math.floor(o.lon * 100)), []):
            if abs(o.lat - la) <= 0.0003 and abs(o.lon - lo) <= 0.0003: return kind
        return None
    kind_of = {o.oid: point_of(o) for o in occ}
    c.execute("SELECT name FROM core.country_boundaries"); cnames = [r[0] for r in c.fetchall()] + ["Nigeria", "Guinea", "Guyana", "Zaire", "Malaya"]
    at = collections.Counter(o.key for o in occ); by_oid = {o.oid: o for o in occ}
    real = [o for o in occ if kind_of[o.oid] is None and o.pa not in ("REGIONAL", "UNRELIABLE")
            and not re.search(r"province|district|unspecified|summary of", o.name or "", re.I)]
    by_tok, by_set, freq = collections.defaultdict(list), collections.defaultdict(list), collections.Counter()
    for o in real:
        t = toks(o.name); by_set[(o.country, t)].append(o)
        for w in t: by_tok[(o.country, w)].append(o); freq[(o.country, w)] += 1
    def strong(t): return frozenset(w for w in t if w not in WEAK and len(w) >= 4)

    def matches(o, t):
        """Candidate same-site records for o: list of (rank, record, km). rank 0 = same name words, 1 = same distinctive words,
        2 = o's distinctive words all in the other (more specific) name, 3 = the other name is one item of o's list name ('A/B/C').
        Numbers in the names must agree; unless the names are the same, the shared distinctive words must be rare in the country (<= 3 records)."""
        st = strong(t); pool = {}
        rare = min(st, key=lambda w: freq[(o.country, w)])
        if freq[(o.country, rare)] <= 400:
            for x in by_tok.get((o.country, rare), []):
                if t <= toks(x.name) or st <= strong(toks(x.name)): pool[x.oid] = x
        tl = sorted(t)
        if len(tl) <= 6:
            for k in range(1, len(tl) + 1):
                for sub in itertools.combinations(tl, k):
                    if set(sub) & st:
                        for x in by_set.get((o.country, frozenset(sub)), []): pool[x.oid] = x
        out = []
        for x in pool.values():
            if o.src != "migration_usgs_myb2024_20261111" and o.comm and x.comm and not (o.comm & x.comm): continue  # 2024 yearbook lists products
            xt = toks(x.name); xs = strong(xt)
            if xt == t: rank = 0
            elif xs == st: rank = 1
            elif st < xs: rank = 2
            elif xs and xs < st and "/" in (o.name or ""): rank = 3
            else: continue
            if nums(o.name) != nums(x.name): continue  # 'Veta 3' is not 'Veta 4', '6 de Agosto' is not '28 de Agosto'
            # unless the names are the same, the shared distinctive word must be rare in the country (<= 3 records): 'Santa Cecilia' is not 'Cecilia Constantina'
            if not (rank == 0 and norm(o.name) == norm(x.name)) and min(freq[(o.country, w)] for w in (st & xs)) > 3: continue
            out.append((rank, x, km(o.lat, o.lon, x.lat, x.lon)))
        return [z for z in out if z[2] >= 1]

    def pick(o, cands, kind, adm1):
        if adm1: cands = [z for z in cands if not z[1].adm1 or z[1].adm1 == adm1]
        cap = None if kind == "COUNTRY" else (1500 if adm1 else 700)
        if cap: cands = [z for z in cands if z[2] <= cap]
        if not cands: return None, "no same-name record elsewhere"
        best = min(z[0] for z in cands); use = [z for z in cands if z[0] == best]
        groups = []
        for z in sorted(use, key=lambda z: z[2]):
            for gp in groups:
                if km(gp[0][1].lat, gp[0][1].lon, z[1].lat, z[1].lon) < 10: gp.append(z); break
            else: groups.append([z])
        if len(groups) > 1: return None, "same name at %d different places" % len(groups)
        return sorted(groups[0], key=lambda z: (z[1].pa is not None, at[z[1].key] >= 3, z[1].src == "migration_mrds_20261014", z[1].oid))[0], ""

    mem = []
    for o in occ:
        kind = kind_of[o.oid]
        if not kind or o.src not in SOURCES or (kind == "QUEBEC_CITY" and o.src != "migration_usgs_myb2024_20261111"): continue
        mem.append((o, kind))
    # state/province of each placeholder point (from its members' best matches; Quebec City point = Quebec), used to reject other provinces
    votes = collections.defaultdict(collections.Counter)
    for o, kind in mem:
        t = toks(o.name)
        if kind == "PROVINCE" and strong(t):
            z, _ = pick(o, [z for z in matches(o, t) if z[0] <= 1], kind, None)
            if z and z[1].adm1: votes[(round(o.lat, 3), round(o.lon, 3))][z[1].adm1] += 1
    padm = {k: v.most_common(1)[0][0] for k, v in votes.items() if v.most_common(1)[0][1] >= 2 and v.most_common(1)[0][1] >= 0.67 * sum(v.values())}
    print("provinces inferred for", len(padm), "of", len({(round(o.lat, 3), round(o.lon, 3)) for o, k in mem if k == "PROVINCE"}), "province points")
    rows = []
    for o, kind in mem:
        adm1 = "Quebec" if kind == "QUEBEC_CITY" else padm.get((round(o.lat, 3), round(o.lon, 3)))
        row = dict(occurrence_id=o.oid, name=o.name, country=o.country, lat=o.lat, lon=o.lon, point_kind=kind, point_province=adm1 or "",
                   created_by=o.src, old_pa=o.pa or "", action="REGIONAL", new_lat=o.lat, new_lon=o.lon, new_pa="REGIONAL", twin_id="", twin_name="",
                   twin_source="", twin_km="", reason="")
        other = [cn for cn in cnames if cn != o.country and len(cn) > 3 and re.search(r"\b%s\b" % re.escape(cn), o.name or "", re.I)
                 and not (o.country or "").startswith(cn)]
        if other:
            row.update(action="UNRELIABLE", new_pa="UNRELIABLE", reason="name refers to " + other[0]); rows.append(row); continue
        t = toks(o.name)
        if not strong(t) or re.search(r"province|district|unspecified|summary of", o.name or "", re.I):
            row["reason"] = "no distinctive name"; rows.append(row); continue
        if o.oid in MANUAL:
            x = by_oid[MANUAL[o.oid]]; z, why = (9, x, km(o.lat, o.lon, x.lat, x.lon)), ""
        else:
            z, why = pick(o, matches(o, t), kind, adm1)
        if not z:
            row["reason"] = why; rows.append(row); continue
        rank, x, d = z
        row.update(action="SNAP", new_lat=x.lat, new_lon=x.lon, new_pa=x.pa or "SNAPPED", twin_id=x.oid, twin_name=x.name, twin_source=x.src,
                   twin_km=round(d, 1), reason={0: "same name", 1: "same distinctive words", 2: "more specific name", 3: "item of list name", 9: "manual (reviewed)"}[rank])
        rows.append(row)
    return rows


def note(r):
    where = LABEL[r["point_kind"]]
    if r["action"] == "SNAP":
        src = SRC_LABEL.get(r["twin_source"], r["twin_source"])
        return (f"POSITION (18 Dec 2026): the source point ({r['lat']:.4f}, {r['lon']:.4f}) was {where}, not the site. Moved to the position of "
                f"occurrence {r['twin_id']} '{r['twin_name']}' from {src} (same name in the same country, {r['twin_km']} km away); the two records "
                f"describe the same site.")
    if r["action"] == "UNRELIABLE":
        return (f"POSITION (18 Dec 2026): the source point is {where} of {r['country']}, but the {r['reason']}: country and position are both "
                f"unreliable.")
    return (f"POSITION (18 Dec 2026): the source gives only a regional position - the point is {where}, not the site, and no matching record with "
            f"a site position was found. Do not use it for distances or map overlays.")


def candidates(c):
    """Re-run the survey that produced POINTS: every coordinate shared by 3+ active occurrences, with country-centroid distance."""
    c.execute("""WITH k AS (SELECT round(lat::numeric, 4) la, round(lon::numeric, 4) lo, count(*) n, count(position_accuracy) flagged,
                                   string_agg(DISTINCT created_by, '|') srcs, min(country_name) country, (array_agg(name ORDER BY occurrence_id))[1:5] names
                            FROM core.occurrences WHERE is_active AND geom IS NOT NULL GROUP BY 1, 2 HAVING count(*) >= 3),
                      ce AS (SELECT name, ST_Centroid(geom) g FROM core.country_boundaries
                             UNION ALL SELECT name, (SELECT ST_Centroid(d.geom) FROM ST_Dump(b.geom) d ORDER BY ST_Area(d.geom) DESC LIMIT 1) FROM core.country_boundaries b)
                 SELECT k.*, (SELECT round((ST_Distance(ce.g::geography, ST_SetSRID(ST_MakePoint(k.lo, k.la), 4326)::geography) / 1000)::numeric, 1)
                              FROM ce ORDER BY ce.g <-> ST_SetSRID(ST_MakePoint(k.lo, k.la), 4326) LIMIT 1) country_centroid_km
                 FROM k ORDER BY n DESC""")
    cols = [d[0] for d in c.description]; out = c.fetchall()
    near = lambda la, lo: any(abs(la - a) <= 0.0003 and abs(lo - b) <= 0.0003 for a, b, _ in POINTS)
    with open(CAND_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols + ["in_points"])
        for r in out: w.writerow(list(r) + [near(float(r[0]), float(r[1]))])
    print("shared points", len(out), "->", CAND_CSV)


def save_links(c, table, ids, keycol="occurrence_id"):
    c.execute(f"INSERT INTO {LINKS} (tbl, occurrence_id, action, payload) SELECT %s, t.{keycol}, 'deleted', to_jsonb(t) FROM {table} t WHERE t.{keycol} = ANY(%s)",
              (table, ids))
    n = c.rowcount; c.execute(f"DELETE FROM {table} WHERE {keycol} = ANY(%s)", (ids,)); return n


def apply(g, c, rows):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if c.fetchone()[0]: sys.exit(f"{BAK} exists - already applied (run --undo first)")
    ids = [r["occurrence_id"] for r in rows]; snap = [r["occurrence_id"] for r in rows if r["action"] == "SNAP"]
    c.execute(f"""CREATE TABLE {BAK} AS SELECT occurrence_id, geom, position_accuracy, comments, modified_by, modified_date
                  FROM core.occurrences WHERE occurrence_id = ANY(%s)""", (ids,))
    c.execute(f"""CREATE TABLE {LINKS} (id serial PRIMARY KEY, tbl text, occurrence_id integer, action text, payload jsonb)""")
    c.execute(f"COMMENT ON TABLE {BAK} IS %s", (f"{TAG}: positions, flags and comments before the fix; restore with fix_placeholder_positions_20261218.py --undo",))
    c.execute("CREATE TEMP TABLE fx (occurrence_id integer PRIMARY KEY, lat float8, lon float8, pa text, note text) ON COMMIT DROP")
    execute_values(c, "INSERT INTO fx VALUES %s", [(r["occurrence_id"], r["new_lat"], r["new_lon"], r["new_pa"], note(r)) for r in rows])
    c.execute(f"""UPDATE core.occurrences o SET geom = CASE WHEN fx.lat = o.lat AND fx.lon = o.lon THEN o.geom ELSE ST_SetSRID(ST_MakePoint(fx.lon, fx.lat), 4326) END,
                         position_accuracy = fx.pa, comments = CASE WHEN coalesce(o.comments, '') = '' THEN fx.note ELSE o.comments || E'\\n' || fx.note END,
                         modified_by = %s, modified_date = now()
                  FROM fx WHERE fx.occurrence_id = o.occurrence_id""", (TAG,))
    print("occurrences updated", c.rowcount, collections.Counter(r["action"] for r in rows))
    for t in ("core.occurrence_geology_map", "core.occurrence_water_risk", "core.occurrence_footprints"):
        print(t, "rows removed", save_links(c, t, ids))
    c.execute(f"""INSERT INTO {LINKS} (tbl, occurrence_id, action, payload)
                  SELECT 'geochem.sample_occurrence_links', occurrence_id, 'deleted', to_jsonb(t) FROM geochem.sample_occurrence_links t WHERE occurrence_id = ANY(%s)""", (ids,))
    c.execute("CREATE TEMP TABLE fs ON COMMIT DROP AS SELECT DISTINCT sample_id FROM geochem.sample_occurrence_links WHERE occurrence_id = ANY(%s)", (ids,))
    c.execute("DELETE FROM geochem.sample_occurrence_links WHERE occurrence_id = ANY(%s)", (ids,)); print("sample links removed", c.rowcount)
    c.execute(f"""INSERT INTO {LINKS} (tbl, occurrence_id, action, payload)
                  SELECT 'is_nearest', l.occurrence_id, 'nearest_before', jsonb_build_object('sample_id', l.sample_id, 'is_nearest', l.is_nearest)
                  FROM geochem.sample_occurrence_links l JOIN fs USING (sample_id)""")
    c.execute("""UPDATE geochem.sample_occurrence_links l SET is_nearest = (l.occurrence_id = x.occ)
                 FROM (SELECT DISTINCT ON (sample_id) sample_id, occurrence_id occ FROM geochem.sample_occurrence_links JOIN fs USING (sample_id)
                       ORDER BY sample_id, distance_m, occurrence_id) x
                 WHERE x.sample_id = l.sample_id AND l.is_nearest IS DISTINCT FROM (l.occurrence_id = x.occ)""")
    print("is_nearest re-set on other links", c.rowcount)
    # rebuild per-point links at the new position (SNAP records only)
    c.execute("""INSERT INTO core.occurrence_geology_map (occurrence_id, unit_id, polygon_id)
                 SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, p.unit_id, p.polygon_id
                 FROM core.occurrences o JOIN core.geology_map_polygons p ON ST_Intersects(p.geom, o.geom)
                 WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, ST_Area(p.geom)""", (snap,)); print("geology map links rebuilt", c.rowcount)
    c.execute("""INSERT INTO core.occurrence_water_risk (occurrence_id, string_id, pfaf_id)
                 SELECT DISTINCT ON (o.occurrence_id) o.occurrence_id, u.string_id, u.pfaf_id
                 FROM core.occurrences o JOIN core.water_risk_units u ON ST_Intersects(u.geom, o.geom)
                 WHERE o.occurrence_id = ANY(%s) ORDER BY o.occurrence_id, u.area_km2""", (snap,)); print("water risk links rebuilt", c.rowcount)
    c.execute("""INSERT INTO core.occurrence_footprints (occurrence_id, footprint_id, distance_m)
                 SELECT o.occurrence_id, f.footprint_id, round(ST_Distance(o.geog, f.geom::geography)::numeric, 0)
                 FROM core.occurrences o JOIN core.mine_footprints f ON ST_DWithin(f.geom::geography, o.geog, 1000)
                 WHERE o.occurrence_id = ANY(%s)""", (snap,)); print("footprint links rebuilt", c.rowcount)
    c.execute(f"GRANT SELECT ON {BAK}, {LINKS} TO cm_app_readonly")


def undo(g, c):
    c.execute("SELECT to_regclass(%s)", (BAK,))
    if not c.fetchone()[0]: sys.exit("nothing to undo")
    c.execute(f"SELECT array_agg(occurrence_id) FROM {BAK}"); ids = c.fetchone()[0]
    for t in ("core.occurrence_geology_map", "core.occurrence_water_risk", "core.occurrence_footprints", "geochem.sample_occurrence_links"):
        c.execute(f"DELETE FROM {t} WHERE occurrence_id = ANY(%s)", (ids,))
        c.execute(f"INSERT INTO {t} SELECT (jsonb_populate_record(NULL::{t}, payload)).* FROM {LINKS} WHERE tbl = %s AND action = 'deleted'", (t,))
        print(t, "rows restored", c.rowcount)
    c.execute(f"""UPDATE geochem.sample_occurrence_links l SET is_nearest = (x.payload->>'is_nearest')::boolean
                  FROM {LINKS} x WHERE x.action = 'nearest_before' AND (x.payload->>'sample_id')::bigint = l.sample_id AND x.occurrence_id = l.occurrence_id""")
    print("is_nearest restored", c.rowcount)
    c.execute(f"""UPDATE geochem.sample_occurrence_links l SET is_nearest = true FROM {LINKS} x
                  WHERE x.tbl = 'geochem.sample_occurrence_links' AND x.action = 'deleted' AND (x.payload->>'is_nearest')::boolean
                    AND (x.payload->>'sample_id')::bigint = l.sample_id AND x.occurrence_id = l.occurrence_id""")
    c.execute(f"""UPDATE core.occurrences o SET geom = b.geom, position_accuracy = b.position_accuracy, comments = b.comments,
                         modified_by = b.modified_by, modified_date = b.modified_date
                  FROM {BAK} b WHERE b.occurrence_id = o.occurrence_id AND o.modified_by = %s""", (TAG,))
    print("occurrences restored", c.rowcount)
    c.execute(f"DROP TABLE {LINKS}, {BAK}")


if __name__ == "__main__":
    g, c = connect(); t0 = time.time()
    if UNDO:
        undo(g, c); g.commit(); print("UNDONE - now rerun the conflict and facility rebuilds listed in the docstring"); sys.exit()
    rows = plan(c)
    with open(PLAN_CSV, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()) + ["note"]); w.writeheader()
        for r in rows: w.writerow({**r, "note": note(r)})
    print("records", len(rows), dict(collections.Counter(r["action"] for r in rows)), "points", len({r['point_kind'] + str(round(r['lat'], 3)) + str(round(r['lon'], 3)) for r in rows}),
          "plan ->", PLAN_CSV)
    if REVIEW:
        candidates(c); g.rollback(); sys.exit()
    apply(g, c, rows)
    if DRY:
        g.rollback(); print("DRY - rolled back", round(time.time() - t0), "s"); sys.exit()
    g.commit(); print("COMMITTED", round(time.time() - t0), "s - now run the conflict and facility rebuilds listed in the docstring")
