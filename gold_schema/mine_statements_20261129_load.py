"""Structured reserve/resource rows for 16 major mines (29 Nov 2026), one row per published class (and published totals), never summed,
linked to the summary documents 573-588 (tag claude_mine_statements_20261129). Figures verified against the owners' documents.
Earlier rows for these mines (e.g. Geoscience Australia OZMIN 2011-2016) are left as history.
Usage: python mine_statements_20261129_load.py [--dry | --undo]"""
import os, sys, psycopg2

TAG = "claude_mine_statements_20261129"
CU, LI, REE, U, PT, GR = 1106, 1089, 1123, 1102, 1120, 994
# key: (occurrence_id, doc_id, commodity_id, standard, effective date, basis comment)
MINE = {
 "escondida": (446688, 573, CU, "JORC 2012", "2026-06-30", "BHP Annual Report 2026; 100% of deposit (BHP 57.5%); resources INCLUSIVE of reserves"),
 "grasberg": (1225404, 574, CU, "S-K 1300", "2025-12-31", "Freeport 2025 10-K; 100% (FCX 48.76% of PTFI); resources EXCLUSIVE of reserves; grades also Au/Ag"),
 "cerro_verde": (366591, 575, CU, "S-K 1300", "2025-12-31", "Freeport 2025 10-K; 100% (FCX 55.08%); resources EXCLUSIVE of reserves; also Mo/Ag"),
 "kamoa_kakula": (1199605, 576, CU, "NI 43-101", "2025-12-31", "Ivanhoe release 31 Mar 2026; 100% (Ivanhoe 39.6%, Zijin 39.6%); resources INCLUSIVE of reserves"),
 "oyu_tolgoi": (575674, 577, CU, "JORC 2012", "2025-12-31", "Rio Tinto update 19 Feb 2026; 100% (Rio 66%, 56% for HDN Extension/Heruga); also Au/Ag"),
 "collahuasi": (356322, 578, CU, "JORC 2012", "2025-12-31", "Anglo American ORMR 2025; 100% (Anglo 44%, Glencore 44%); resources EXCLUSIVE of reserves; %TCu"),
 "mogalakwena": (1197812, 579, PT, "SAMREC 2016", "2025-12-31", "Valterra ORMR 2025; 100%; grades/contained are 4E (Pt+Pd+Rh+Au); resources EXCLUSIVE of reserves"),
 "cigar_lake": (606688, 580, U, "NI 43-101", "2025-12-31", "Cameco 2025 statement; 100% (Cameco ~54.5% at the time); resources EXCLUSIVE of reserves; tonnage in kt"),
 "greenbushes": (812400, 581, LI, "JORC 2012", "2025-12-31", "IGO ASX 12 Feb 2026 (CY25); 100% (IGO 24.99%); resources INCLUSIVE of reserves"),
 "pilgangoora": (813028, 582, LI, "JORC 2012", "2026-06-30", "PLS ASX 16 Oct 2026; 100%; reserve point = post crushing and sorting; resources INCLUSIVE"),
 "mt_holland": (815654, 583, LI, "S-K 1300", "2025-12-31", "SQM 2025 20-F; 100% (SQM 50%, Wesfarmers 50%); resources EXCLUSIVE of reserves"),
 "salar_de_atacama": (1227901, 584, LI, "S-K 1300", "2025-12-31", "Novandino/SQM TRS 13 Apr 2026; brine in Mm3, Li metal (LCE = 5.323 x Li); resources EXCLUSIVE"),
 "thacker_pass": (578715, 585, LI, "S-K 1300", "2025-12-31", "Lithium Americas 2025 10-K; 100% (LAC 62%, GM 38%); S-K 1300 resources EXCLUSIVE of reserves"),
 "mountain_pass": (3800, 586, REE, "S-K 1300", "2025-12-31", "MP Materials 2025 10-K; 100%; MILLION SHORT TONS; resources EXCLUSIVE of reserves, LREE only"),
 "mt_weld": (3798, 587, REE, "JORC 2012", "2026-06-30", "Lynas 2026 Annual Report; 100%; resources INCLUSIVE of reserves"),
 "balama": (1198683, 588, GR, "JORC 2012", "2025-12-31", "Syrah reserves page (31 Dec 2025); 100%; inclusive/exclusive not stated (treat as inclusive)"),
}
# (key, zone, classification, tonnage, t_unit, grade, g_unit, contained, c_unit, cutoff, cutoff_unit, extra comment)
R = [
 ("escondida", "Full SaL", "Proven", 146, "Mt", 0.83, "% Cu", None, None, None, None, ""),
 ("escondida", "Full SaL", "Probable", 34, "Mt", 0.61, "% Cu", None, None, None, None, ""),
 ("escondida", "Sulphide", "Proven", 3090, "Mt", 0.60, "% Cu", None, None, None, None, "concentrator feed"),
 ("escondida", "Sulphide", "Probable", 1400, "Mt", 0.54, "% Cu", None, None, None, None, "concentrator feed"),
 ("escondida", "Sulphide Leach", "Proven", 1170, "Mt", 0.38, "% Cu", None, None, None, None, ""),
 ("escondida", "Sulphide Leach", "Probable", 237, "Mt", 0.37, "% Cu", None, None, None, None, ""),
 ("escondida", "Oxide", "Measured", 70, "Mt", 0.55, "% Cu", None, None, None, None, ""),
 ("escondida", "Oxide", "Indicated", 13, "Mt", 0.53, "% Cu", None, None, None, None, ""),
 ("escondida", "Oxide", "Inferred", 2.0, "Mt", 0.51, "% Cu", None, None, None, None, ""),
 ("escondida", "Oxide", "Measured+Indicated+Inferred", 84, "Mt", 0.54, "% Cu", 454, "kt Cu", None, None, "published total"),
 ("escondida", "Mixed", "Measured", 40, "Mt", 0.47, "% Cu", None, None, None, None, ""),
 ("escondida", "Mixed", "Indicated", 36, "Mt", 0.48, "% Cu", None, None, None, None, ""),
 ("escondida", "Mixed", "Inferred", 20, "Mt", 0.45, "% Cu", None, None, None, None, ""),
 ("escondida", "Mixed", "Measured+Indicated+Inferred", 96, "Mt", 0.46, "% Cu", 442, "kt Cu", None, None, "published total"),
 ("escondida", "Sulphide", "Measured", 4710, "Mt", 0.56, "% Cu", None, None, None, None, ""),
 ("escondida", "Sulphide", "Indicated", 3990, "Mt", 0.53, "% Cu", None, None, None, None, ""),
 ("escondida", "Sulphide", "Inferred", 9060, "Mt", 0.53, "% Cu", None, None, None, None, ""),
 ("escondida", "Sulphide", "Measured+Indicated+Inferred", 17800, "Mt", 0.55, "% Cu", 97900, "kt Cu", None, None, "published total (parts sum 17,760 Mt; BHP rounding)"),
 ("grasberg", "Grasberg Block Cave", "Proven", 114, "Mt", 1.26, "% Cu", None, None, None, None, "0.65 g/t Au, 3.02 g/t Ag"),
 ("grasberg", "Grasberg Block Cave", "Probable", 358, "Mt", 0.97, "% Cu", None, None, None, None, "0.66 g/t Au, 2.95 g/t Ag"),
 ("grasberg", "Grasberg Block Cave", "Proven+Probable", 472, "Mt", 1.04, "% Cu", None, None, None, None, "0.66 g/t Au, 2.97 g/t Ag"),
 ("grasberg", "DMLZ", "Proven", 75, "Mt", 0.91, "% Cu", None, None, None, None, "0.72 g/t Au"),
 ("grasberg", "DMLZ", "Probable", 276, "Mt", 0.65, "% Cu", None, None, None, None, "0.48 g/t Au"),
 ("grasberg", "DMLZ", "Proven+Probable", 350, "Mt", 0.71, "% Cu", None, None, None, None, "0.53 g/t Au"),
 ("grasberg", "Big Gossan", "Proven+Probable", 47, "Mt", 2.23, "% Cu", None, None, None, None, "0.94 g/t Au"),
 ("grasberg", "Kucing Liar", "Proven", 136, "Mt", 1.07, "% Cu", None, None, None, None, "0.94 g/t Au"),
 ("grasberg", "Kucing Liar", "Probable", 333, "Mt", 1.01, "% Cu", None, None, None, None, "0.86 g/t Au"),
 ("grasberg", "Kucing Liar", "Proven+Probable", 469, "Mt", 1.03, "% Cu", None, None, None, None, "0.88 g/t Au"),
 ("grasberg", "District (milling)", "Measured", 388, "Mt", 0.77, "% Cu", None, None, None, None, "0.64 g/t Au"),
 ("grasberg", "District (milling)", "Indicated", 2457, "Mt", 0.66, "% Cu", None, None, None, None, "0.55 g/t Au"),
 ("grasberg", "District (milling)", "Measured+Indicated", 2845, "Mt", 0.65, "% Cu", None, None, None, None, "FCX share 1,387 Mt"),
 ("grasberg", "District (milling)", "Inferred", 318, "Mt", 0.43, "% Cu", None, None, None, None, "0.33 g/t Au"),
 ("cerro_verde", "Mill", "Proven", 726, "Mt", 0.36, "% Cu", None, None, 0.13, "% CuEq", ""),
 ("cerro_verde", "Mill", "Probable", 3059, "Mt", 0.34, "% Cu", None, None, 0.13, "% CuEq", ""),
 ("cerro_verde", "Mill", "Proven+Probable", 3785, "Mt", 0.34, "% Cu", None, None, 0.13, "% CuEq", "FCX share 2,085 Mt; 0.01% Mo; ~24.4 bn lb recoverable Cu"),
 ("cerro_verde", "ROM leach", "Proven+Probable", 75, "Mt", 0.21, "% Cu", None, None, 0.08, "% CuEq", ""),
 ("cerro_verde", "Milling", "Measured", 107, "Mt", 0.28, "% Cu", None, None, 0.11, "% CuEq", ""),
 ("cerro_verde", "Milling", "Indicated", 1626, "Mt", 0.33, "% Cu", None, None, 0.11, "% CuEq", ""),
 ("cerro_verde", "Milling", "Inferred", 408, "Mt", 0.33, "% Cu", None, None, 0.11, "% CuEq", ""),
 ("kamoa_kakula", "Complex", "Probable", 466, "Mt", 2.82, "% Cu", 13.1, "Mt Cu", 1.5, "% TCu", "all Probable; cut-off 1.5-2.0% TCu by mine"),
 ("kamoa_kakula", "Complex", "Indicated", 1272, "Mt", 2.65, "% Cu", 34, "Mt Cu", 1.0, "% TCu", "Kamoa 750 Mt @2.73%, Kakula 523 Mt @2.53%"),
 ("kamoa_kakula", "Complex", "Inferred", 336, "Mt", 1.8, "% Cu", 6.1, "Mt Cu", 1.0, "% TCu", ""),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Proven", 241, "Mt", 0.54, "% Cu", None, None, None, None, "0.39 g/t Au (Oyut open pit)"),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Probable", 895, "Mt", 0.92, "% Cu", None, None, None, None, "0.28 g/t Au, 2.08 g/t Ag"),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Proven+Probable", 1136, "Mt", 0.84, "% Cu", None, None, None, None, "0.30 g/t Au, 1.90 g/t Ag; Rio share recoverable 5.42 Mt Cu"),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Measured", 87, "Mt", 1.32, "% Cu", None, None, None, None, "0.49 g/t Au"),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Indicated", 696, "Mt", 1.06, "% Cu", None, None, None, None, "0.38 g/t Au"),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Inferred", 3530, "Mt", 0.60, "% Cu", None, None, None, None, "0.29 g/t Au; incl. Hugo Dummett South and Heruga"),
 ("oyu_tolgoi", "Total Oyu Tolgoi", "Measured+Indicated+Inferred", 4314, "Mt", 0.69, "% Cu", None, None, None, None, "published total; inclusive/exclusive not stated in release text"),
 ("collahuasi", "Sulphide flotation", "Proven", 651.4, "Mt", 0.99, "% TCu", 6459, "kt Cu", 0.60, "% TCu", ""),
 ("collahuasi", "Sulphide flotation", "Probable", 1979.1, "Mt", 0.95, "% TCu", 18799, "kt Cu", 0.60, "% TCu", ""),
 ("collahuasi", "Sulphide flotation", "Proven+Probable", 2630.5, "Mt", 0.96, "% TCu", 25258, "kt Cu", 0.60, "% TCu", "also 692 kt Mo; reserve life 63 yr"),
 ("collahuasi", "Low-grade sulphide", "Proven+Probable", 1147.3, "Mt", 0.46, "% TCu", 5313, "kt Cu", 0.30, "% TCu", ""),
 ("collahuasi", "Low-grade stockpile", "Probable", 298.3, "Mt", 0.54, "% TCu", 1619, "kt Cu", None, None, ""),
 ("collahuasi", "Sulphide flotation", "Measured+Indicated", 1047.6, "Mt", 0.90, "% TCu", 9411, "kt Cu", 0.60, "% TCu", ""),
 ("collahuasi", "Sulphide flotation", "Inferred", 2931.3, "Mt", 0.90, "% TCu", 26384, "kt Cu", 0.60, "% TCu", ""),
 ("collahuasi", "Low-grade sulphide", "Measured+Indicated", 441.2, "Mt", 0.47, "% TCu", 2077, "kt Cu", 0.30, "% TCu", ""),
 ("collahuasi", "Low-grade sulphide", "Inferred", 2204.5, "Mt", 0.47, "% TCu", 10299, "kt Cu", 0.30, "% TCu", ""),
 ("collahuasi", "Oxide and mixed leach", "Measured+Indicated", 75.1, "Mt", 0.70, "% TCu", 529, "kt Cu", 0.35, "% TCu", ""),
 ("collahuasi", "Oxide and mixed leach", "Inferred", 115.1, "Mt", 0.50, "% TCu", 579, "kt Cu", 0.35, "% TCu", ""),
 ("mogalakwena", "Total", "Proven", 780.7, "Mt", 3.05, "g/t 4E", 76.6, "Moz 4E", None, None, "open pit"),
 ("mogalakwena", "Total", "Probable", 396.9, "Mt", 2.89, "g/t 4E", 36.9, "Moz 4E", None, None, "incl. 55.9 Mt stockpile @1.36"),
 ("mogalakwena", "Total", "Proven+Probable", 1177.6, "Mt", 3.00, "g/t 4E", 113.5, "Moz 4E", None, None, "reserve life 85 yr; mining right to 2040"),
 ("mogalakwena", "Total", "Measured", 178.1, "Mt", 2.62, "g/t 4E", 15.0, "Moz 4E", 1.0, "g/t 4E", "exclusive; OP cut-off 1.0, UG 2.0 g/t"),
 ("mogalakwena", "Total", "Indicated", 1258.2, "Mt", 2.50, "g/t 4E", 101.1, "Moz 4E", 1.0, "g/t 4E", "exclusive"),
 ("mogalakwena", "Total", "Inferred", 529.1, "Mt", 2.85, "g/t 4E", 48.5, "Moz 4E", 1.0, "g/t 4E", "exclusive"),
 ("mogalakwena", "Total", "Measured+Indicated+Inferred", 1965.4, "Mt", 2.61, "g/t 4E", 164.6, "Moz 4E", None, None, "exclusive total; inclusive total 3,196.1 Mt / 285.1 Moz"),
 ("cigar_lake", "Cigar Lake", "Proven", 263.7, "kt", 17.06, "% U3O8", 99.2, "Mlb U3O8", None, None, ""),
 ("cigar_lake", "Cigar Lake", "Probable", 215.3, "kt", 15.43, "% U3O8", 73.2, "Mlb U3O8", None, None, ""),
 ("cigar_lake", "Cigar Lake", "Proven+Probable", 479.0, "kt", 16.33, "% U3O8", 172.4, "Mlb U3O8", None, None, "Cameco share 94.1 Mlb"),
 ("cigar_lake", "Cigar Lake", "Measured", 82.3, "kt", 5.00, "% U3O8", 9.1, "Mlb U3O8", None, None, ""),
 ("cigar_lake", "Cigar Lake", "Indicated", 153.8, "kt", 5.07, "% U3O8", 17.2, "Mlb U3O8", None, None, ""),
 ("cigar_lake", "Cigar Lake", "Inferred", 163.4, "kt", 5.55, "% U3O8", 20.0, "Mlb U3O8", None, None, ""),
 ("greenbushes", "Greenbushes", "Proven", 1, "Mt", 2.1, "% Li2O", None, None, None, None, "stockpiles"),
 ("greenbushes", "Greenbushes", "Probable", 176, "Mt", 1.9, "% Li2O", 3.3, "Mt Li2O", 0.5, "% Li2O", "~8.2 Mt LCE in situ"),
 ("greenbushes", "Greenbushes", "Proven+Probable", 176, "Mt", 1.9, "% Li2O", 3.3, "Mt Li2O", 0.5, "% Li2O", "published total (rounding)"),
 ("greenbushes", "Greenbushes", "Measured", 1, "Mt", 2.1, "% Li2O", None, None, None, None, ""),
 ("greenbushes", "Greenbushes", "Indicated", 319, "Mt", 1.6, "% Li2O", 5, "Mt Li2O", 0.3, "% Li2O", ""),
 ("greenbushes", "Greenbushes", "Inferred", 137, "Mt", 1.4, "% Li2O", 2, "Mt Li2O", 0.3, "% Li2O", "incl. new underground 132 Mt"),
 ("greenbushes", "Greenbushes", "Measured+Indicated+Inferred", 457, "Mt", 1.6, "% Li2O", 7, "Mt Li2O", None, None, "published total; ~18 Mt LCE"),
 ("pilgangoora", "Pilgangoora", "Proven", 14.8, "Mt", 1.23, "% Li2O", 0.2, "Mt Li2O", None, None, "post crushing and sorting"),
 ("pilgangoora", "Pilgangoora", "Probable", 234.4, "Mt", 1.24, "% Li2O", 2.9, "Mt Li2O", None, None, "incl. maiden underground 46.5 Mt @1.50%"),
 ("pilgangoora", "Pilgangoora", "Proven+Probable", 249.2, "Mt", 1.24, "% Li2O", 3.1, "Mt Li2O", None, None, "ROM basis would be 297.3 Mt @1.05%; 109 ppm Ta2O5"),
 ("pilgangoora", "Pilgangoora", "Measured", 15, "Mt", 1.28, "% Li2O", 0.2, "Mt Li2O", 0.2, "% Li2O", ""),
 ("pilgangoora", "Pilgangoora", "Indicated", 326, "Mt", 1.32, "% Li2O", 4.3, "Mt Li2O", 0.2, "% Li2O", ""),
 ("pilgangoora", "Pilgangoora", "Inferred", 62, "Mt", 1.37, "% Li2O", 0.8, "Mt Li2O", 0.2, "% Li2O", ""),
 ("pilgangoora", "Pilgangoora", "Measured+Indicated+Inferred", 403, "Mt", 1.33, "% Li2O", 5.3, "Mt Li2O", None, None, "published total; 121 ppm Ta2O5"),
 ("mt_holland", "Earl Grey", "Proven", 38.5, "Mt", 1.56, "% Li2O", None, None, 0.5, "% Li2O", "in situ"),
 ("mt_holland", "Earl Grey", "Probable", 43.7, "Mt", 1.38, "% Li2O", None, None, 0.5, "% Li2O", ""),
 ("mt_holland", "Earl Grey", "Proven+Probable", 84.7, "Mt", 1.45, "% Li2O", None, None, 0.5, "% Li2O", "incl. 2.5 Mt Proven stockpiles @0.89%"),
 ("mt_holland", "Earl Grey", "Measured", 32.3, "Mt", 1.33, "% Li2O", None, None, 0.5, "% Li2O", ""),
 ("mt_holland", "Earl Grey", "Indicated", 57.0, "Mt", 1.34, "% Li2O", None, None, 0.5, "% Li2O", ""),
 ("mt_holland", "Earl Grey", "Inferred", 31.7, "Mt", 1.20, "% Li2O", None, None, 0.5, "% Li2O", ""),
 ("salar_de_atacama", "Brine (2026-2030)", "Proven", 62, "Mm3 brine", 0.25, "wt% Li", 0.09, "Mt Li", None, None, "extracted after ponds; 0.50 Mt LCE"),
 ("salar_de_atacama", "Brine (2026-2030)", "Probable", 78, "Mm3 brine", 0.27, "wt% Li", 0.13, "Mt Li", None, None, "0.67 Mt LCE"),
 ("salar_de_atacama", "Brine (2026-2030)", "Proven+Probable", 140, "Mm3 brine", 0.27, "wt% Li", 0.22, "Mt Li", None, None, "1.17 Mt LCE; 3.08 Mt K"),
 ("salar_de_atacama", "Brine", "Measured", 3036, "Mm3 brine", 0.19, "wt% Li", 8.35, "Mt Li", 0.095, "wt% Li", ""),
 ("salar_de_atacama", "Brine", "Indicated", 1874, "Mm3 brine", 0.15, "wt% Li", 4.07, "Mt Li", 0.095, "wt% Li", ""),
 ("salar_de_atacama", "Brine", "Inferred", 3204, "Mm3 brine", 0.15, "wt% Li", 5.63, "Mt Li", 0.095, "wt% Li", ""),
 ("thacker_pass", "Thacker Pass", "Proven", 269.5, "Mt", 3180, "ppm Li", 4.5, "Mt LCE", None, None, ""),
 ("thacker_pass", "Thacker Pass", "Probable", 787.1, "Mt", 2320, "ppm Li", 9.7, "Mt LCE", None, None, ""),
 ("thacker_pass", "Thacker Pass", "Proven+Probable", 1056.7, "Mt", 2540, "ppm Li", 14.3, "Mt LCE", None, None, "LAC 62% basis 655.2 Mt / 8.9 Mt LCE"),
 ("thacker_pass", "Thacker Pass", "Measured", 277.1, "Mt", 2180, "ppm Li", 3.2, "Mt LCE", 858, "ppm Li", "S-K 1300 exclusive; NI 43-101 inclusive M 560.8 Mt"),
 ("thacker_pass", "Thacker Pass", "Indicated", 2396.6, "Mt", 2060, "ppm Li", 26.3, "Mt LCE", 858, "ppm Li", "S-K 1300 exclusive; NI 43-101 inclusive I 3,225.2 Mt"),
 ("thacker_pass", "Thacker Pass", "Inferred", 1981.5, "Mt", 2070, "ppm Li", 21.6, "Mt LCE", 858, "ppm Li", ""),
 ("mountain_pass", "Mountain Pass", "Proven", 1.03, "Mst (short tons)", 4.22, "% TREO", None, None, 2.50, "% TREO", "stockpiles"),
 ("mountain_pass", "Mountain Pass", "Probable", 27.93, "Mst (short tons)", 5.95, "% TREO", None, None, 2.50, "% TREO", "in situ"),
 ("mountain_pass", "Mountain Pass", "Proven+Probable", 28.96, "Mst (short tons)", 5.89, "% TREO", 1.96, "Mst REO", 2.50, "% TREO", ""),
 ("mountain_pass", "Mountain Pass", "Indicated", 5.29, "Mst (short tons)", 3.50, "% TREO", None, None, 2.15, "% TREO", "exclusive"),
 ("mountain_pass", "Mountain Pass", "Inferred", 14.16, "Mst (short tons)", 4.65, "% TREO", None, None, 2.15, "% TREO", "exclusive"),
 ("mt_weld", "Mt Weld", "Proven", 20.9, "Mt", 7.3, "% TREO", 1530, "kt REO", 2.8, "% TREO", "incl. stockpiles 1.5 Mt and tailings 1.8 Mt"),
 ("mt_weld", "Mt Weld", "Probable", 10.6, "Mt", 4.5, "% TREO", 480, "kt REO", 2.8, "% TREO", ""),
 ("mt_weld", "Mt Weld", "Proven+Probable", 31.5, "Mt", 6.4, "% TREO", 2010, "kt REO", 2.8, "% TREO", ""),
 ("mt_weld", "Mt Weld", "Measured", 22.8, "Mt", 7.3, "% TREO", 1664, "kt REO", 2.5, "% TREO", "incl. stockpiles and tailings"),
 ("mt_weld", "Mt Weld", "Indicated", 15.3, "Mt", 4.3, "% TREO", 652, "kt REO", 2.5, "% TREO", ""),
 ("mt_weld", "Mt Weld", "Inferred", 71.1, "Mt", 3.2, "% TREO", 2294, "kt REO", 2.5, "% TREO", ""),
 ("mt_weld", "Mt Weld", "Measured+Indicated+Inferred", 109.2, "Mt", 4.2, "% TREO", 4610, "kt REO", 2.5, "% TREO", "published total"),
 ("balama", "Balama", "Probable", 109.6, "Mt", 16.3, "% TGC", 17.8, "Mt graphite", 7.2, "% TGC", "all Probable; Ativa/Mualia/Mepiche/stockpiles"),
 ("balama", "Balama", "Measured", 21, "Mt", 16.8, "% TGC", None, None, 5, "% TGC", "Ativa"),
 ("balama", "Balama", "Indicated", 240, "Mt", 13.0, "% TGC", None, None, 5, "% TGC", ""),
 ("balama", "Balama", "Inferred", 773, "Mt", 11.0, "% TGC", None, None, 5, "% TGC", ""),
 ("balama", "Balama", "Measured+Indicated+Inferred", 1035, "Mt", 11.6, "% TGC", None, None, 5, "% TGC", "published total"),
]

HERE = os.path.dirname(os.path.abspath(__file__))
ENV = {}
for l in open(os.path.join(HERE, "..", ".env"), encoding="utf-8"):
    l = l.strip()
    if l and not l.startswith("#") and "=" in l:
        k, v = l.split("=", 1); ENV[k.strip()] = v.strip().strip('"').strip("'")
g = psycopg2.connect(host=ENV["LITHODAT_DB_HOST"], port=ENV["LITHODAT_DB_PORT"], dbname="interzona_cm", user=ENV["LITHODAT_DB_USER"], password=ENV["LITHODAT_DB_PASSWORD"])
c = g.cursor()
if "--undo" in sys.argv:
    c.execute("DELETE FROM core.resource_estimates WHERE created_by = %s", (TAG,)); print("deleted", c.rowcount); g.commit(); sys.exit()
for k, (occ, doc, *_r) in MINE.items():
    c.execute("SELECT name FROM core.occurrences WHERE occurrence_id = %s AND is_active", (occ,)); r = c.fetchone(); assert r, (k, occ)
    c.execute("SELECT title FROM docs.documents WHERE document_id = %s", (doc,)); t = c.fetchone(); assert t and t[0].lower().startswith(k.split("_")[0][:5]), (k, doc, t)
c.execute("SELECT count(*) FROM core.resource_estimates WHERE created_by = %s", (TAG,)); assert c.fetchone()[0] == 0, "already loaded"
for row in R:
    assert len(row) == 12 and row[0] in MINE and len(row[2]) <= 30 and len(row[4]) <= 20 and len(row[6]) <= 20 and (row[8] is None or len(row[8]) <= 20), row
print(len(R), "rows for", len(MINE), "mines")
if "--dry" in sys.argv: sys.exit("dry run")
for (k, zone, cls, t, tu, gr, gu, cm, cu, co, cou, extra) in R:
    occ, doc, com, std, eff, basis = MINE[k]
    c.execute("""INSERT INTO core.resource_estimates (occurrence_id, commodity_id, classification, reporting_standard, effective_date, tonnage, tonnage_unit,
                 grade, grade_unit, contained_metal, contained_metal_unit, cutoff_grade, cutoff_grade_unit, source_document_id, is_active, created_by,
                 created_date, source_system, zone_name, comments) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,true,%s,now(),'COMPANY_STATEMENT',%s,%s)""",
              (occ, com, cls, std, eff, t, tu, gr, gu, cm, cu, co, cou, doc, TAG, zone, basis + (f"; {extra}" if extra else "")))
g.commit(); print("loaded", len(R))
