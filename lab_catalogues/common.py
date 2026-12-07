"""Shared helpers for parsing laboratory catalogue PDFs into Lab Method / Lab Method Analyte rows."""
import re
import pymupdf

ELEMENTS = set("""H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn Ga Ge As Se Br Kr
Rb Sr Y Zr Nb Mo Tc Ru Rh Pd Ag Cd In Sn Sb Te I Xe Cs Ba La Ce Pr Nd Pm Sm Eu Gd Tb Dy Ho Er Tm Yb Lu Hf Ta W Re
Os Ir Pt Au Hg Tl Pb Bi Po At Rn Fr Ra Ac Th Pa U""".split())
OXIDE_RE = re.compile(r"^(?:[A-Z][a-z]?\d*){1,3}O\d*$")
EXTRA_ANALYTES = {"LOI", "TOT/C", "TOT/S", "TC", "TS"}


def tokens(page):
    """Words with position and font size; subscript digits merged into the preceding token (SiO + 2 -> SiO2)."""
    out = []
    for b in page.get_text("dict")["blocks"]:
        for l in b.get("lines", []):
            for s in l["spans"]:
                txt = s["text"]
                x0, y0, x1, y1 = s["bbox"]
                if not txt.strip():
                    continue
                # split span into words keeping approximate x positions
                n = max(len(txt), 1)
                for m in re.finditer(r"\S+", txt):
                    wx0 = x0 + (x1 - x0) * m.start() / n
                    wx1 = x0 + (x1 - x0) * m.end() / n
                    out.append({"t": m.group(), "x0": wx0, "x1": wx1, "y0": y0, "y1": y1, "size": s["size"]})
    # merge subscripts: small digit token touching the previous token on the same line
    out.sort(key=lambda w: (round(w["y1"]), w["x0"]))
    merged = []
    for w in out:
        if merged and re.fullmatch(r"\d", w["t"]) and w["size"] < merged[-1]["size"] * 0.85 \
                and abs(w["x0"] - merged[-1]["x1"]) < 3 and abs(w["y0"] - merged[-1]["y0"]) < 6:
            merged[-1]["t"] += w["t"]
            merged[-1]["x1"] = w["x1"]
            continue
        merged.append(dict(w))
    return merged


NOT_ANALYTES = {"HNO3", "HClO4", "H2SO4", "H2O2", "HF", "HCl", "NaOH", "KOH", "Na2O2", "IO"}


def is_analyte(t):
    t = t.rstrip("*").rstrip("†")
    if t in NOT_ANALYTES:
        return False
    return t in ELEMENTS or t in EXTRA_ANALYTES or bool(OXIDE_RE.match(t) and t not in ELEMENTS)


def clean_analyte(t):
    return t.rstrip("*").rstrip("†")


UNIT_FACTORS = {"ppb": 0.001, "ppm": 1.0, "g/t": 1.0, "%": 10000.0}


def parse_value(s):
    """'0.5 ppm' / '1,000 ppm' / '0.01 %' / '10000ppb' -> (value, unit) or (None, None)."""
    s = s.replace(",", "").replace(" ", "")
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)(ppb|ppm|%|g/t)?", s)
    if not m:
        return None, None
    return float(m.group(1)), m.group(2)


def lines_of(words, tol=3.0):
    """Group words into lines by y-centre; small subscript digits join the nearest line just above them."""
    def is_sub(w):
        if not re.fullmatch(r"\d{1,2}", w["t"]):
            return False
        yc = (w["y0"] + w["y1"]) / 2
        nb = [v for v in words if v is not w and -7 <= yc - (v["y0"] + v["y1"]) / 2 <= 7
              and v["x1"] <= w["x0"] + 3 and w["x0"] - v["x1"] < 4]
        return bool(nb) and max(v["size"] for v in nb) * 0.72 > w["size"]
    subs = [w for w in words if is_sub(w)]
    sub_ids = {id(w) for w in subs}
    ws = sorted((w for w in words if id(w) not in sub_ids), key=lambda w: (w["y0"] + w["y1"]) / 2)
    lines = []
    for w in ws:
        yc = (w["y0"] + w["y1"]) / 2
        if lines and abs(lines[-1]["yc"] - yc) <= tol:
            lines[-1]["w"].append(w)
        else:
            lines.append({"yc": yc, "w": [w]})
    for s_ in subs:
        yc = (s_["y0"] + s_["y1"]) / 2
        cands = [l for l in lines if -2 <= yc - l["yc"] <= 7 and any(
            v["x1"] <= s_["x0"] + 3 and s_["x0"] - v["x1"] < 4 for v in l["w"])]
        if cands:
            min(cands, key=lambda l: abs(yc - l["yc"]))["w"].append(s_)
    for l in lines:
        l["w"].sort(key=lambda w: w["x0"])
    return lines


TYPO_FIX = {"AI2O3": "Al2O3", "AI": "Al", "CI": "Cl"}  # catalogues sometimes print capital I for l


def join_analyte(ws):
    """Concatenate element-column tokens (Al 2 O 3 -> Al2O3) and return a clean analyte or None."""
    if not ws:
        return None
    t = "".join(w["t"] for w in sorted(ws, key=lambda w: w["x0"])).replace("†", "")
    t = t.rstrip("*")
    t = TYPO_FIX.get(t, t)
    return t if is_analyte(t) else None


# ---- vocabularies (agreed with Lithodat in July 2026; extend as needed) ----
def digestion_of(text):
    t = text.lower()
    if re.search(r"multi-acid|four.acid|4-acid|four acid", t):
        return "Four-Acid Digest", "Near-total"
    if "aqua regia" in t:
        return "Aqua Regia", "Partial"
    if re.search(r"fire assay|lead collection", t):
        return "Fire Assay (Lead Collection)", "Total"
    if re.search(r"sodium peroxide|peroxide|na ?2 ?o ?2", t):
        return "Sodium Peroxide Fusion", "Total"
    if re.search(r"koh fusion", t):
        return "Potassium Hydroxide Fusion", "Total"
    if re.search(r"na ?2 ?co ?3|carbonate fusion", t):
        return "Sodium Carbonate Fusion", "Total"
    if re.search(r"lithium borate|li borate|borate fusion|tetraborate|metaborate|fused (?:disc|bead)|fusion disc", t):
        return "Lithium Borate Fusion", "Total"
    if "cyanide" in t:
        return "Cyanide Leach", "Partial"
    if "leach" in t:
        return "Leach", "Partial"
    return None, None


def technique_of(text):
    t = text.lower().replace("icp-aes", "icp-es")
    if "icp-es/ms" in t or ("icp-es" in t and "icp-ms" in t) or re.search(r"icp-oes\s*\+\s*ms", t):
        return "ICP-OES/ICP-MS"
    for k, v in [("laser ablation", "LA-ICP-MS"), ("icp-ms", "ICP-MS"), ("icp-es", "ICP-OES"), ("icp-oes", "ICP-OES"),
                 ("icp finish", "ICP-OES"), ("aa finish", "AAS"), ("aas finish", "AAS"), ("ion chromatography", "Ion chromatography"),
                 ("ion selective electrode", "Ion-selective electrode"), ("induction furnace", "Combustion (IR)"),
                 ("ir combustion", "Combustion (IR)"), ("coulomet", "Coulometry"), ("irms", "IRMS"), ("ftir", "FTIR"),
                 ("calculat", "Calculation"), ("thermogravimetric", "Gravimetric (TGA)"), ("loss on ignition", "Gravimetric (TGA)"),
                 ("fire assay / aas", "AAS"), ("cvaa", "CV-AAS"), ("icp-oes + ms", "ICP-OES/ICP-MS"), ("icp-oes+ms", "ICP-OES/ICP-MS"),
                 ("inaa", "INAA"), ("– aa", "AAS"), ("- aa", "AAS"), ("/aas", "AAS"), ("aas", "AAS"), ("titration", "Titration"),
                 ("gravimetric", "Gravimetric"), ("aas", "AAS"), ("xrf", "XRF"), ("leco", "Combustion (LECO)"),
                 ("combustion", "Combustion (LECO)"), ("titration", "Titration"), ("cold vapour", "CV-AAS"),
                 ("photonassay", "PhotonAssay")]:
        if k in t:
            return v
    return None


CODE_TECH_ALS = [(r"-MS|MS\d", "ICP-MS"), (r"-ICP|ICP\d", "ICP-OES"), (r"-AA\d|-AA", "AAS"), (r"-GRA", "Gravimetric"),
                 (r"XRF", "XRF"), (r"-IR\d|-IR", "Combustion (IR)"), (r"-VOL", "Titration"), (r"-ISTP", "IRMS"),
                 (r"-IC\d", "Ion chromatography"), (r"-ELE", "Ion-selective electrode"), (r"-PA\d", "PhotonAssay")]
CODE_DIG_ALS = [(r"(?:ICP|MS|AA|OG)4\d|ICP41|MS41", ("Aqua Regia", "Partial")),
                (r"(?:ICP|MS|OG)6\d|ICP61|MS61", ("Four-Acid Digest", "Near-total")),
                (r"(?:ICP|MS)8[1-5]|MS81", ("Lithium Borate Fusion", "Total")),
                (r"(?:ICP|MS)89|ICP89", ("Sodium Peroxide Fusion", "Total")),
                (r"(?:ICP|AA|GRA|MS)2[1-6]\b|PGM-", ("Fire Assay (Lead Collection)", "Total"))]
CODE_BV = [(r"^AQ|^AR", ("Aqua Regia", "Partial")), (r"^MA", ("Four-Acid Digest", "Near-total")),
           (r"^FA|^FS", ("Fire Assay (Lead Collection)", "Total")), (r"^LF|^XF|^LA", ("Lithium Borate Fusion", "Total")),
           (r"^PF", ("Sodium Peroxide Fusion", "Total")), (r"^CN", ("Cyanide Leach", "Partial")), (r"^LH", ("Leach", "Partial"))]
CODE_TECH_BV = [(r"^XF", "XRF"), (r"^LA", "LA-ICP-MS"), (r"^TC", "Combustion (IR)"), (r"^(?:AQ|MA)2", "ICP-OES/ICP-MS"),
                (r"^(?:AQ|MA)3", "ICP-OES"), (r"^(?:AQ|MA|AR)4", "AAS")]


CODE_DIG_SGS = [(r"_(?:ICP|IMS|HAS)2\dB|_ICP21|_IMS21", ("Aqua Regia", "Partial")), (r"_(?:ICP|IMS)4\dQ", ("Four-Acid Digest", "Near-total")),
                (r"_(?:ICP|IMS)9[0-2][AQ]|_IMS91Q", ("Sodium Peroxide Fusion", "Total")), (r"_(?:ICP|IMS)95A", ("Lithium Borate Fusion", "Total")),
                (r"_XRF7[26]", ("Lithium Borate Fusion", "Total")), (r"_FA[AIMPG]|_FAS|_FAI", ("Fire Assay (Lead Collection)", "Total"))]
CODE_TECH_SGS = [(r"_IMS|_MMI", "ICP-MS"), (r"_ICP", "ICP-OES"), (r"_FAI", "ICP-OES"), (r"_FAM", "ICP-MS"), (r"_FAA|_AAS|_HAS", "AAS"),
                 (r"_FAG|_BUL", "Gravimetric"), (r"_XRF|XRF", "XRF"), (r"_CSA|_CSB", "Combustion (IR)"), (r"_CON|_CLA", "Titration"),
                 (r"_ISE", "Ion-selective electrode"), (r"_CVA", "CV-AAS"), (r"PAAU|_PA", "PhotonAssay")]
# Actlabs lithogeochemistry packages: fusion and technique printed above each matrix column (pages 14-15)
CODE_DIG_ACT = [(r"^4(?:B|C|A|E| Litho)", ("Lithium Borate Fusion", "Total")), (r"^1[ABC]", ("Fire Assay (Lead Collection)", "Total"))]
CODE_TECH_ACT = [(r"^4B2", "ICP-MS"), (r"^4B$", "ICP-OES"), (r"^4 Litho", "ICP-OES/ICP-MS"), (r"^4C$", "XRF"),
                 (r"^4A", "INAA"), (r"^4E", "INAA + ICP-OES/ICP-MS")]
CODE_DIG_MSA = [(r"^(?:IMS|ICP|ICA)-1", ("Aqua Regia", "Partial")), (r"^(?:IMS|ICP|ICF)-2", ("Four-Acid Digest", "Near-total")),
                (r"^PER-|^MET-5", ("Sodium Peroxide Fusion", "Total")), (r"^WR[AX]-", ("Lithium Borate Fusion", "Total")),
                (r"^FAS-|^CON-|^AuAg|^MET-FA", ("Fire Assay (Lead Collection)", "Total")), (r"^AU-CN", ("Cyanide Leach", "Partial"))]
CODE_TECH_MSA = [(r"^IMS-", "ICP-MS"), (r"^(?:ICP|ICA|ICF|PER|WRA)-", "ICP-OES"), (r"^WRX-", "XRF"), (r"^STI-", "Titration"),
                 (r"^CPA-", "PhotonAssay"), (r"^NAA-", "INAA")]


def from_code(lab, code):
    """(digestion, category, technique) implied by the lab's code convention, or Nones."""
    dig = cat = tech = None
    tbl_d, tbl_t = {"ALS": (CODE_DIG_ALS, CODE_TECH_ALS), "Bureau Veritas": (CODE_BV, CODE_TECH_BV),
                    "SGS": (CODE_DIG_SGS, CODE_TECH_SGS), "MSALABS": (CODE_DIG_MSA, CODE_TECH_MSA),
                    "Actlabs": (CODE_DIG_ACT, CODE_TECH_ACT)}.get(lab, ([], []))
    for pat, v in tbl_d:
        if re.search(pat, code):
            dig, cat = v; break
    for pat, v in tbl_t:
        if re.search(pat, code):
            tech = v; break
    return dig, cat, tech


def weight_of(text):
    m = re.search(r"(\d+(?:\.\d+)?)\s?g\b(?!/)", text)
    return float(m.group(1)) if m else None
